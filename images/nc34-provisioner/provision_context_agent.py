#!/usr/bin/env python3

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree

import yaml


APP_ID = "context_agent"
APP_LINE = re.compile(r"^context_agent \([^\n]+\): ([^\s]+) \[(enabled|disabled)\]$", re.MULTILINE)
CONTAINER_PATH = "/tmp/genasis-context-agent-info.xml"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def command(*arguments):
    timeout = 600 if "--wait-finish" in arguments else 60
    try:
        result = subprocess.run(arguments, capture_output=True, text=True, check=False, timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"Command timed out: {arguments[0]} {arguments[1]}") from error
    require(result.returncode == 0, f"Command failed: {' '.join(arguments)}: {result.stderr.strip()}")
    return result.stdout


def occ(container, *arguments):
    return command("docker", "exec", "-i", container, "occ", *arguments)


def installed_version(container):
    output = occ(container, "app_api:app:list")
    matches = APP_LINE.findall(output)
    require(len(matches) <= 1, "Ambiguous Context Agent AppAPI listing")
    return matches[0] if matches else None


def verify_lock(lock_path, xml_path):
    lock = yaml.safe_load(lock_path.read_text(encoding="utf-8"))
    require(lock.get("schema") == 1, "Unexpected package lock schema")
    entry = lock["context_agent"]
    require(entry["version"] == "2.13.0.1", "Unexpected Context Agent version")
    require(entry["source_commit"] in entry["info_xml_url"], "Context Agent XML URL is not commit-pinned")
    require(hashlib.sha256(xml_path.read_bytes()).hexdigest() == entry["info_xml_sha256"], "Context Agent XML hash mismatch")
    info = ElementTree.parse(xml_path).getroot()
    require(info.findtext("id") == APP_ID and info.findtext("version") == entry["version"], "Context Agent XML identity mismatch")
    docker_install = info.find("external-app/docker-install")
    require(docker_install is not None, "Context Agent XML has no Docker install definition")
    image = "/".join((docker_install.findtext("registry", ""), docker_install.findtext("image", "")))
    image += ":" + docker_install.findtext("image-tag", "")
    require(image == entry["image"].split("@sha256:", 1)[0], "Context Agent XML image lock mismatch")
    require(docker_install.findtext("image-tag") == entry["version"], "Context Agent XML image tag mismatch")
    return entry


def verify_image_digest(entry, image_id):
    digests = json.loads(command("docker", "image", "inspect", "--format", "{{json .RepoDigests}}", image_id))
    locked_digest = entry["image"].replace(":" + entry["version"] + "@sha256:", "@sha256:")
    require(locked_digest in digests, "Context Agent runtime image digest mismatch")


def version_parts(version):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", version):
        return None
    return tuple(int(part) for part in version.split("."))


def is_newer_version(current, desired):
    current_parts = version_parts(current)
    desired_parts = version_parts(desired)
    if current_parts is None or desired_parts is None:
        return None
    width = max(len(current_parts), len(desired_parts))
    return current_parts + (0,) * (width - len(current_parts)) > desired_parts + (0,) * (width - len(desired_parts))


def verify_runtime_health():
    for _ in range(30):
        state = command("docker", "inspect", "--format", "{{.State.Running}} {{.State.Health.Status}}", "nc_app_context_agent").split()
        if state == ["true", "healthy"]:
            return
        require(state == ["true", "starting"], "Context Agent container is not running and healthy")
        time.sleep(2)
    raise RuntimeError("Context Agent did not become healthy")


def verify_runtime_image(entry):
    state = command("docker", "inspect", "--format", "{{.State.Running}} {{.Image}}", "nc_app_context_agent").split()
    require(len(state) == 2 and state[0] == "true", "Context Agent container is not running")
    verify_image_digest(entry, state[1])


def repair_stale_network(entry, project):
    state = command("docker", "inspect", "--format", "{{.State.Running}} {{.Image}}", "nc_app_context_agent").split()
    require(len(state) == 2 and state[0] == "false", "Network repair requires a stopped Context Agent container")
    verify_image_digest(entry, state[1])
    existing = json.loads(command("docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", "nc_app_context_agent"))
    require(isinstance(existing, dict) and len(existing) == 1, "Context Agent network identity is ambiguous")
    network_name, attachment = next(iter(existing.items()))
    require(network_name.endswith("-harp-net"), "Context Agent is not on the reviewed HaRP network")
    require(isinstance(attachment, dict) and isinstance(attachment.get("NetworkID"), str), "Context Agent network ID is unavailable")
    require(isinstance(project, str) and project, "Compose project is required for network repair")
    harp_ids = command("docker", "ps", "-a", "--filter", f"label=com.docker.compose.project={project}",
                       "--filter", "label=com.docker.compose.service=harp", "--format", "{{.ID}}").splitlines()
    require(len(harp_ids) == 1, "HaRP Compose identity is ambiguous")
    harp_id = harp_ids[0]
    harp_state = command("docker", "inspect", "--format", "{{.State.Running}}", harp_id).strip()
    require(harp_state == "true", "HaRP container is not running")
    harp_networks = json.loads(command("docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", harp_id))
    require(isinstance(harp_networks, dict) and network_name in harp_networks, "HaRP network identity changed")
    current_id = command("docker", "network", "inspect", network_name, "--format", "{{.Id}}").strip()
    require(current_id and harp_networks[network_name].get("NetworkID") == current_id, "HaRP network readback differs")
    require(attachment["NetworkID"], "Context Agent network ID is unavailable")
    if attachment["NetworkID"] != current_id:
        command("docker", "network", "connect", network_name, "nc_app_context_agent")
    command("docker", "start", "nc_app_context_agent")
    verify_runtime_image(entry)
    repaired = json.loads(command("docker", "inspect", "--format", "{{json .NetworkSettings.Networks}}", "nc_app_context_agent"))
    require(repaired.get(network_name, {}).get("NetworkID") == current_id, "Context Agent network repair readback failed")
    for _ in range(30):
        health = command("docker", "inspect", "--format", "{{.State.Health.Status}}", "nc_app_context_agent").strip()
        if health == "healthy":
            return
        require(health == "starting", "Context Agent is unhealthy after network repair")
        time.sleep(2)
    require(False, "Context Agent did not become healthy after network repair")


def provision(container, lock_path, xml_path, expected_current=None, repair_runtime=False, project=None):
    entry = verify_lock(lock_path, xml_path)
    status = occ(container, "status", "--output=json")
    state = json.loads(status)
    require(state.get("installed") is True and state.get("maintenance") is False, "Nextcloud is not online")
    require(str(state.get("versionstring", "")).startswith("34."), "Nextcloud is not major version 34")
    occ(container, "app_api:daemon:list")

    current = installed_version(container)
    if repair_runtime:
        require(current == (entry["version"], "enabled"), "Network repair requires the exact enabled Context Agent version")
        repair_stale_network(entry, project)
        return "repaired-current"
    re_register = False
    if current is not None:
        version, enabled = current
        if version == entry["version"]:
            try:
                verify_runtime_image(entry)
            except RuntimeError as error:
                recovered = False
                if "container is not running" in str(error) and isinstance(project, str) and project:
                    try:
                        repair_stale_network(entry, project)
                        recovered = True
                    except RuntimeError:
                        if enabled != "disabled":
                            raise
                if not recovered:
                    if enabled != "disabled":
                        raise
                    # AppAPI update skips an unchanged version. A disabled
                    # registration with a missing or wrong-image container is
                    # removed without deleting its data, then re-registered.
                    occ(container, "app_api:app:unregister", APP_ID, "--force")
                    require(installed_version(container) is None, "Context Agent registration remained after removal")
                    current = None
                    re_register = True
            if not re_register:
                verify_runtime_health()
                if enabled == "disabled":
                    occ(container, "app_api:app:enable", APP_ID)
                    require(installed_version(container) == (entry["version"], "enabled"), "Context Agent did not re-enable")
                    return "recovered-current"
                return "already-current"
        if current is not None:
            newer = is_newer_version(version, entry["version"])
            if newer is not False:
                verify_runtime_health()
                if enabled == "disabled":
                    occ(container, "app_api:app:enable", APP_ID)
                    require(installed_version(container) == (version, "enabled"), "Existing Context Agent did not re-enable")
                return "preserved-newer" if newer else "preserved-uncomparable"
            require(expected_current == version, "Context Agent upgrade requires the observed current version")
    else:
        require(expected_current is None, "Expected Context Agent is absent")

    command("docker", "cp", str(xml_path), f"{container}:{CONTAINER_PATH}")
    try:
        remote_hash = command("docker", "exec", "-i", container, "sha256sum", CONTAINER_PATH).split()[0]
        require(remote_hash == entry["info_xml_sha256"], "Container XML hash mismatch")
        if current is None:
            occ(container, "app_api:app:register", APP_ID, "--info-xml", CONTAINER_PATH, "--wait-finish")
        else:
            occ(container, "app_api:app:update", APP_ID, "--info-xml", CONTAINER_PATH, "--wait-finish")
    finally:
        command("docker", "exec", "-u", "0", "-i", container, "rm", "-f", CONTAINER_PATH)

    updated = installed_version(container)
    require(updated is not None and updated[0] == entry["version"], "Context Agent AppAPI version readback mismatch")
    verify_runtime_image(entry)
    verify_runtime_health()
    if updated[1] == "disabled":
        occ(container, "app_api:app:enable", APP_ID)
    require(installed_version(container) == (entry["version"], "enabled"), "Context Agent AppAPI readback mismatch")
    return "recovered-current" if re_register else ("installed" if current is None else "updated")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--info-xml", required=True, type=Path)
    parser.add_argument("--expected-current")
    parser.add_argument("--repair-runtime", action="store_true")
    parser.add_argument("--project")
    arguments = parser.parse_args()
    print(provision(arguments.container, arguments.lock, arguments.info_xml, arguments.expected_current, arguments.repair_runtime, arguments.project))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, KeyError, ValueError, ElementTree.ParseError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
