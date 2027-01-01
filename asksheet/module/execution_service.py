import os
from typing import Optional

from injector import Module, provider

from asksheet.ces import code_execution_service_factory
from asksheet.ces.common import Manager
from asksheet.config.module_config import ModuleConfig


class ExecutionServiceConfig(ModuleConfig):
    def _configure(self) -> None:
        self._set_name("execution_service")
        self.env_dir = self._get_path(
            "env_dir",
            os.path.join(self.src.app_base_path, "env"),
        )
        self.kernel_mode = self._get_str(
            "kernel_mode",
            "container",
        )
        assert self.kernel_mode in ["local", "container"], f"Invalid kernel mode: {self.kernel_mode}"
        if self.kernel_mode == "local":
            print(
                "AskSheet is running in `local` mode: AI-written code runs on this machine. "
                "For better security, use `container` mode (needs Docker).",
            )
        self.custom_image = self._get_str(
            "custom_image",
            default=None,
            required=False,
        )


class ExecutionServiceModule(Module):
    def __init__(self) -> None:
        self.manager: Optional[Manager] = None

    @provider
    def provide_executor_manager(self, config: ExecutionServiceConfig) -> Manager:
        if self.manager is None:
            self.manager = code_execution_service_factory(
                env_dir=config.env_dir,
                kernel_mode=config.kernel_mode,
                custom_image=config.custom_image,
            )
        return self.manager
