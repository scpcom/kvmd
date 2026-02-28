import asyncio

from aiohttp.web import Request
from aiohttp.web import Response

from .... import aiotools
from .... import aioproc
from ....logging import get_logger

from ....htserver import exposed_http
from ....htserver import make_json_response


# ======
class NanokvmApi:
    def __init__(self) -> None:

        self.__system_lock = aiotools.AioExclusiveRegion(RuntimeError)
        self.__ssh_lock = aiotools.AioExclusiveRegion(RuntimeError)
        self.__mdns_lock = aiotools.AioExclusiveRegion(RuntimeError)
        self.__hdmi_lock = aiotools.AioExclusiveRegion(RuntimeError)

    @exposed_http("GET", "/nanokvm/nanokvm_version")
    async def __nanokvm_version_handler(self, _req: Request) -> Response:
        try:
            version = await aiotools.read_file("/kvmapp/version")
            version = version.strip()
            return make_json_response({"version": version})
        except FileNotFoundError:
            get_logger(0).error("NanoKVM version file not found")
            return make_json_response({"version": "0.0.0"})
        except Exception as err:
            get_logger(0).error("Error reading NanoKVM version: %s", err)
            return make_json_response({"version": "0.0.0"})

    @exposed_http("GET", "/nanokvm/pikvm_version")
    async def __pikvm_version_handler(self, _req: Request) -> Response:
        try:
            version = await aiotools.read_file("/etc/kvmd/version")
            version = version.strip()
            return make_json_response({"version": version})
        except FileNotFoundError:
            get_logger(0).error("PiKVM version file not found")
            return make_json_response({"version": "0.0.0"})
        except Exception as err:
            get_logger(0).error("Error reading PiKVM version: %s", err)
            return make_json_response({"version": "0.0.0"})

    @exposed_http("POST", "/nanokvm/switch_to_nanokvm")
    async def __switch_to_nanokvm_handler(self, _req: Request) -> Response:
        try:
            with self.__system_lock:
                proc = await aioproc.log_process(
                    ["sudo", "/etc/kvmd/scripts/switch_to_nanokvm.sh"],
                    get_logger(0),
                    prefix="NanoKVM Switch"
                )
                if proc.returncode != 0:
                    return make_json_response({"error": f"Process failed with code {proc.returncode}"}, status=500)
        except self.__system_lock.get_exc_type():
            return make_json_response({"error": "Another system operation is already in progress"}, status=409)
        except Exception as err:
            get_logger(0).error("Failed to switch to NanoKVM: %s", err)
            return make_json_response({"error": str(err)}, status=500)
        return make_json_response()

    @exposed_http("POST", "/nanokvm/ssh_status")
    async def __ssh_status_handler(self, _req: Request) -> Response:
        try:
            (proc_service, output_service) = await aioproc.read_process(
                ["systemctl", "is-active", "ssh.service"]
            )
            (proc_socket, output_socket) = await aioproc.read_process(
                ["systemctl", "is-active", "ssh.socket"]
            )
            service_active = proc_service.returncode == 0 and output_service.strip() == "active"
            socket_active = proc_socket.returncode == 0 and output_socket.strip() == "active"
            is_active = service_active or socket_active
            return make_json_response({"active": is_active})
        except Exception as err:
            get_logger(0).error("Failed to get SSH service status: %s", err)
            return make_json_response({"error": str(err)}, status=500)

    @exposed_http("POST", "/nanokvm/ssh_switch")
    async def __ssh_switch_handler(self, req: Request) -> Response:
        try:
            with self.__ssh_lock:
                state = req.query.get("state", "0")
                logger = get_logger(0)

                if state == "1":
                    proc1 = await aioproc.log_process(
                        ["sudo", "systemctl", "enable", "--now", "ssh.service"],
                        logger,
                        prefix="SSH Enable Service"
                    )
                    proc2 = await aioproc.log_process(
                        ["sudo", "systemctl", "enable", "--now", "ssh.socket"],
                        logger,
                        prefix="SSH Enable Socket"
                    )
                    if proc1.returncode != 0 or proc2.returncode != 0:
                        return make_json_response({"error": "Failed to enable SSH"}, status=500)
                else:
                    proc1 = await aioproc.log_process(
                        ["sudo", "systemctl", "disable", "--now", "ssh.service"],
                        logger,
                        prefix="SSH Disable Service"
                    )
                    proc2 = await aioproc.log_process(
                        ["sudo", "systemctl", "disable", "--now", "ssh.socket"],
                        logger,
                        prefix="SSH Disable Socket"
                    )
                    await aioproc.log_process(
                        ["sudo", "pkill", "sshd"],
                        logger,
                        prefix="SSH Kill"
                    )
                    if proc1.returncode != 0 or proc2.returncode != 0:
                        return make_json_response({"error": "Failed to disable SSH"}, status=500)
                return make_json_response()
        except self.__ssh_lock.get_exc_type():
            return make_json_response({"error": "Another SSH operation is already in progress"}, status=409)
        except Exception as err:
            get_logger(0).error("Error in SSH switch: %s", err)
            return make_json_response({"error": str(err)}, status=500)

    @exposed_http("POST", "/nanokvm/mdns_status")
    async def __mdns_status_handler(self, _req: Request) -> Response:
        try:
            (proc, output) = await aioproc.read_process(
                ["systemctl", "is-active", "avahi-daemon.service"]
            )
            is_active = proc.returncode == 0 and output.strip() == "active"
            return make_json_response({"active": is_active})
        except Exception as err:
            get_logger(0).error("Failed to get mDNS service status: %s", err)
            return make_json_response({"error": str(err)}, status=500)

    @exposed_http("POST", "/nanokvm/mdns_switch")
    async def __mdns_switch_handler(self, req: Request) -> Response:
        try:
            with self.__mdns_lock:
                state = req.query.get("state", "0")
                logger = get_logger(0)

                if state == "1":
                    proc = await aioproc.log_process(
                        ["sudo", "systemctl", "enable", "--now", "avahi-daemon.socket", "avahi-daemon.service"],
                        logger,
                        prefix="mDNS Enable"
                    )
                else:
                    proc = await aioproc.log_process(
                        ["sudo", "systemctl", "disable", "--now", "avahi-daemon.socket", "avahi-daemon.service"],
                        logger,
                        prefix="mDNS Disable"
                    )

                if proc.returncode != 0:
                    return make_json_response({"error": f"mDNS switch failed with code {proc.returncode}"}, status=500)
                return make_json_response()
        except self.__mdns_lock.get_exc_type():
            return make_json_response({"error": "Another mDNS operation is already in progress"}, status=409)
        except Exception as err:
            get_logger(0).error("Error in mDNS switch: %s", err)
            return make_json_response({"error": str(err)}, status=500)

    @exposed_http("POST", "/nanokvm/loop_out_status")
    async def __loop_out_status_handler(self, _req: Request) -> Response:
        try:
            status = await aiotools.read_file("/proc/lt6911_info/loopout_power")
            status = status.strip()
            is_active = status.lower() == "on"
            return make_json_response({"active": is_active})
        except Exception as err:
            get_logger(0).error("Failed to get loop out status: %s", err)
            return make_json_response({"error": str(err)}, status=500)

    @exposed_http("POST", "/nanokvm/loop_out_switch")
    async def __loop_out_switch_handler(self, req: Request) -> Response:
        try:
            with self.__hdmi_lock:
                state = req.query.get("state", "0")
                if state == "1":
                    await aiotools.write_file("/proc/lt6911_info/hdmi_power", "0\n")
                    await aiotools.write_file("/proc/lt6911_info/loopout_power", "1\n")
                    await asyncio.sleep(0.01)
                    await aiotools.write_file("/proc/lt6911_info/hdmi_power", "1\n")
                else:
                    await aiotools.write_file("/proc/lt6911_info/loopout_power", "0\n")
                    await aiotools.write_file("/proc/lt6911_info/hdmi_power", "0\n")
                    await asyncio.sleep(0.01)
                    await aiotools.write_file("/proc/lt6911_info/hdmi_power", "1\n")
                return make_json_response()
        except self.__hdmi_lock.get_exc_type():
            return make_json_response({"error": "Another HDMI operation is already in progress"}, status=409)
        except Exception as err:
            get_logger(0).error("Error in loop out switch: %s", err)
            return make_json_response({"error": str(err)}, status=500)

    @exposed_http("POST", "/nanokvm/reset_hdmi")
    async def __reset_hdmi_handler(self, _req: Request) -> Response:
        try:
            with self.__hdmi_lock:
                await aiotools.write_file("/proc/lt6911_info/power", "0\n")
                await asyncio.sleep(0.01)
                await aiotools.write_file("/proc/lt6911_info/power", "1\n")
        except self.__hdmi_lock.get_exc_type():
            return make_json_response({"error": "Another HDMI operation is already in progress"}, status=409)
        except Exception as err:
            get_logger(0).error("Failed to reset hdmi: %s", err)
            return make_json_response({"error": str(err)}, status=500)
        return make_json_response()
