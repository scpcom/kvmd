import asyncio
import os
import copy
import re
import subprocess
from typing import AsyncGenerator

from ... import aiotools
from ...logging import get_logger
from ...yamlconf import Section
from ...yamlconf import Option
from ...validators.os import valid_abs_path

from . import AtxError
from . import AtxIsBusyError
from . import BaseAtx


class GpioWatcher:
    def __init__(self, gpio_nums: list[int]):
        self.gpio_nums = gpio_nums
        self.gpio_paths: dict[int, str] = {}

    def setup(self) -> None:
        for gpio in self.gpio_nums:
            base_path = f"/sys/class/gpio/gpio{gpio}"
            value_path = os.path.join(base_path, "value")
            direction_path = os.path.join(base_path, "direction")

            if not os.path.exists(base_path):
                with open("/sys/class/gpio/export", "w") as file_handle:
                    file_handle.write(str(gpio))

            with open(direction_path, "w") as file_handle:
                file_handle.write("in")

            self.gpio_paths[gpio] = value_path

    def read_all(self) -> dict:
        result = {}
        for gpio, path in self.gpio_paths.items():
            try:
                with open(path, "r") as file_handle:
                    val = file_handle.read().strip()
                    result[gpio] = val == "1"
            except Exception:
                result[gpio] = False
        return result


class Plugin(BaseAtx):
    def __init__(self, c: Section) -> None:
        super().__init__(c)
        self.__script_path = c.script
        self.__notifier = aiotools.AioNotifier()
        self.__region = aiotools.AioExclusiveRegion(AtxIsBusyError, self.__notifier)

        gpio_list = self._read_led_gpios()
        self.__watcher = GpioWatcher(gpio_list)

    @classmethod
    def get_plugin_options(cls) -> dict:
        return {"script": Option("/etc/kvmd/scripts/atx.sh", type=valid_abs_path)}

    async def sysprep(self) -> None:
        await asyncio.to_thread(self.__watcher.setup)

    def _read_led_gpios(self) -> list[int]:
        gpio_nums = []
        try:
            with open(self.__script_path, "r") as file_handle:
                content = file_handle.read()
            for var in ("PWRLED_GPIO", "HDDLED_GPIO"):
                match = re.search(rf"{var}=\"([^\"]+)\"", content)
                if match:
                    gpio_path = match.group(1)
                    gpio_match = re.search(r"/gpio(\d+)\b", gpio_path)
                    if gpio_match:
                        gpio_nums.append(int(gpio_match.group(1)))
        except Exception as err:
            get_logger(0).error("Failed to read GPIOs from %s: %s", self.__script_path, err)

        return gpio_nums

    async def get_state(self) -> dict:
        try:
            script_exists = os.path.exists(self.__script_path)
            if not script_exists:
                raise AtxError("ATX script not found")

            proc_pwr = await asyncio.create_subprocess_exec(
                self.__script_path, "status", "pwr",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            proc_hdd = await asyncio.create_subprocess_exec(
                self.__script_path, "status", "hdd",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            out_pwr, err_pwr = await proc_pwr.communicate()
            out_hdd, err_hdd = await proc_hdd.communicate()

            if proc_pwr.returncode != 0 or proc_hdd.returncode != 0:
                raise AtxError(
                    f"ATX script failed: {err_pwr.decode().strip()} / {err_hdd.decode().strip()}"
                )

            pwr_led = not ("PWRLED: 1" in out_pwr.decode())
            hdd_led = not ("HDDLED: 1" in out_hdd.decode())

            return {
                "enabled": True,
                "busy": self.__region.is_busy(),
                "acts": {
                    "power": self.__region.is_busy(),
                    "reset": self.__region.is_busy(),
                },
                "leds": {
                    "power": pwr_led,
                    "hdd": hdd_led,
                },
            }

        except Exception as err:
            get_logger(0).error("Failed to get power state: %s", str(err))
            return {
                "enabled": False,
                "busy": self.__region.is_busy(),
                "acts": {
                    "power": False,
                    "reset": False,
                },
                "leds": {
                    "power": False,
                    "hdd": False,
                },
            }

    async def trigger_state(self) -> None:
        self.__notifier.notify(1)

    async def poll_state(self) -> AsyncGenerator[dict, None]:
        prev_gpio_state: dict[int, bool] = {}
        prev_full_state = {}

        current_state = await self.get_state()
        prev_full_state = copy.deepcopy(current_state)
        yield current_state

        while True:
            try:
                await asyncio.wait_for(self.__notifier.wait(), timeout=0.5)
                notified = True
            except asyncio.TimeoutError:
                notified = False

            gpio_state = self.__watcher.read_all()

            if gpio_state != prev_gpio_state or notified:
                new_state = await self.get_state()

                if new_state != prev_full_state:
                    prev_gpio_state = copy.deepcopy(gpio_state)
                    prev_full_state = copy.deepcopy(new_state)
                    yield new_state
                elif notified:
                    yield new_state

    async def cleanup(self) -> None:
        pass

    @aiotools.atomic_fg
    async def __run_cmd(self, action: str, wait: bool) -> None:
        if wait:
            with self.__region:
                await self.__inner_run_cmd(action)
        else:
            await aiotools.run_region_task(
                f"Can't perform ATX {action} operation or operation was not completed",
                self.__region, self.__inner_run_cmd, action,
            )

    async def power_on(self, wait: bool) -> None:
        await self.click_power(wait)

    async def power_off(self, wait: bool) -> None:
        await self.click_power(wait)

    async def power_off_hard(self, wait: bool) -> None:
        await self.click_power_long(wait)

    async def power_reset_hard(self, wait: bool) -> None:
        await self.click_reset(wait)

    async def click_power(self, wait: bool) -> None:
        await self.__run_cmd("click_short", wait)

    async def click_power_long(self, wait: bool) -> None:
        await self.__run_cmd("click_long", wait)

    async def click_reset(self, wait: bool) -> None:
        await self.__run_cmd("click_reset", wait)

    @aiotools.atomic_fg
    async def __inner_run_cmd(self, action: str) -> None:
        action_map = {
            "click_short": "short",
            "click_long": "long",
            "click_reset": "reset",
        }

        script_action = action_map.get(action)
        if not script_action:
            raise AtxError(f"Unsupported action: {action}")

        cmd = ["/bin/bash", self.__script_path, script_action]

        try:
            def run_command() -> subprocess.CompletedProcess:
                return subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)

            try:
                result = await asyncio.to_thread(run_command)

                if result.returncode != 0:
                    error = result.stderr.strip() if result.stderr else "Unknown error"
                    get_logger(0).error("stdout: %s", result.stdout)
                    raise AtxError(f"Failed to execute {cmd}: {error}")

                get_logger(0).info("Executed ATX script action %r", action)

            except subprocess.TimeoutExpired:
                get_logger(0).error("Timeout while executing ATX script %r", action)
                raise AtxError(f"Script timeout while executing {action}")

        except Exception as err:
            get_logger(0).error("Failed to execute ATX script %r: %s", action, str(err))
            raise
