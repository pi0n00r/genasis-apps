from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .render import Render

from .resources import Resources
from .error import RenderError


class Deploy:
    def __init__(self, render_instance: "Render"):
        self._render_instance = render_instance
        self.resources: Resources = Resources(self._render_instance)
        self._replicas: int | None = None

    def set_replicas(self, count: int):
        if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= 8:
            raise RenderError("Task worker replicas must be an integer from 1 to 8")
        self._replicas = count

    def has_deploy(self):
        return self.resources.has_resources() or self._replicas is not None

    def render(self):
        result = {}
        if self.resources.has_resources():
            result["resources"] = self.resources.render()
        if self._replicas is not None:
            result["replicas"] = self._replicas
        return result
