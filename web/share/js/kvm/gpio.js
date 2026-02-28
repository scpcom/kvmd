/*****************************************************************************
#                                                                            #
#    KVMD - The main PiKVM daemon.                                           #
#                                                                            #
#    Copyright (C) 2018-2024  Maxim Devaev <mdevaev@gmail.com>               #
#                                                                            #
#    This program is free software: you can redistribute it and/or modify    #
#    it under the terms of the GNU General Public License as published by    #
#    the Free Software Foundation, either version 3 of the License, or       #
#    (at your option) any later version.                                     #
#                                                                            #
#    This program is distributed in the hope that it will be useful,         #
#    but WITHOUT ANY WARRANTY; without even the implied warranty of          #
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the           #
#    GNU General Public License for more details.                            #
#                                                                            #
#    You should have received a copy of the GNU General Public License       #
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.  #
#                                                                            #
*****************************************************************************/


"use strict";


import {ROOT_PREFIX} from "../vars.js";
import {tools, $, $$} from "../tools.js";
import {wm} from "../wm.js";


export function Gpio(__recorder) {
	var self = this;

	/************************************************************************/

	var __has_model = false;

	/************************************************************************/

	self.setState = function(state) {
		if (state) {
			if (state.model !== undefined) {
				__has_model = true;
				__updateModel(state.model);
			}
			if (__has_model && state.state !== undefined) {
				if (state.state.inputs !== undefined) {
					__updateInputs(state.state.inputs);
				}
				if (state.state.outputs !== undefined) {
					__updateOutputs(state.state.outputs);
				}
			}
		} else {
			__has_model = false;
			for (let el of $$("__gpio-led")) {
				__setLedState(el, false);
			}
			for (let selector of ["__gpio-switch", "__gpio-button"]) {
				for (let el of $$(selector)) {
					tools.el.setEnabled(el, false);
				}
			}
		}
	};

	var __updateInputs = function(inputs) {
		for (let ch in inputs) {
			for (let el of $$(`__gpio-led-${ch}`)) {
				__setLedState(el, inputs[ch].state);
			}
		}
	};

	var __updateOutputs = function(outputs) {
		for (let ch in outputs) {
			for (let type of ["switch", "button"]) {
				for (let el of $$(`__gpio-${type}-${ch}`)) {
					tools.el.setEnabled(el, (outputs[ch].online && !outputs[ch].busy));
				}
			}
			for (let el of $$(`__gpio-switch-${ch}`)) {
				el.checked = outputs[ch].state;
			}
		}
	};

	var __updateModel = function(model) {
		tools.feature.setEnabled($("gpio-dropdown"), model.view.table.length);
		if (model.view.table.length) {
			let title = [];
			let last_is_label = false;
			for (let item of model.view.header.title) {
				if (last_is_label && item.type === "label") {
					title.push("<span></span>");
				}
				last_is_label = (item.type === "label");
				title.push(__createItem(item));
			}
			$("gpio-menu-button").innerHTML = title.join(" ");
		}

		let html = "<table class=\"kv\">";
		for (let row of model.view.table) {
			if (row === null) {
				html += "</table><hr><table class=\"kv\">";
			} else {
				html += "<tr>";
				for (let item of row) {
					if (item.type === "output") {
						item.scheme = model.scheme.outputs[item.channel];
					}
					html += `<td align="center">${__createItem(item)}</td>`;
				}
				html += "</tr>";
			}
		}
		html += "</table>";

		html += `
			<hr>
			<table class="kv">
				<tr>
					<td colspan="2">
						<div style="display: flex; justify-content: space-between; align-items: center; padding: 12px 18px; width: 100%;">
							<div style="display: flex; align-items: center; gap: 15px;">
							<h4 style="margin: 0;">SSH</h4>
							<div class="switch-box">
								<input type="checkbox" id="ssh-switch">
								<label for="ssh-switch">
								<span class="switch-inner"></span>
								<span class="switch"></span>
								</label>
							</div>
							</div>
							<div style="display: flex; align-items: center; gap: 15px;">
							<h4 style="margin: 0;">mDNS</h4>
							<div class="switch-box">
								<input type="checkbox" id="mdns-switch">
								<label for="mdns-switch">
								<span class="switch-inner"></span>
								<span class="switch"></span>
								</label>
							</div>
							</div>
						</div>
					</td>
				</tr>
				<tr>
					<td align="center" colspan="2">
						<div style="display: flex; justify-content: space-between; align-items: center; width: 100%; padding: 6px 18px;">
						<h4 style="margin: 0;">Loop Out</h4>
							<div class="switch-box">
								<input type="checkbox" id="loop-out-switch">
								<label for="loop-out-switch">
								<span class="switch-inner"></span>
								<span class="switch"></span>
								</label>
							</div>
						</div>
					</td>
				</tr>
				<tr>
					<td align="center" colspan="2">
						<div style="display: flex; justify-content: space-between; align-items: center; width: 100%; padding: 6px 18px;">
						<h4 style="margin: 0;">Reset HDMI</h4>
						<div style="margin-left: auto;">
							<button class="button" id="reset-hdmi">Reset</button>
						</div>
						</div>
					</td>
				</tr>
				<tr>
					<td align="center" colspan="2">
						<div style="display: flex; justify-content: space-between; align-items: center; width: 100%; padding: 6px 18px;">
						<h4 style="margin: 0;">Switch to NanoKVM</h4>
						<div style="margin-left: auto;">
							<button class="button" id="switch-to-nanokvm">Switch Now</button>
						</div>
						</div>
					</td>
				</tr>
			</table>
		`;

		$("gpio-menu").innerHTML = html;

		tools.el.setOnClick($("reset-hdmi"), () => __clickResetHDMIButton(true));
		tools.el.setOnClick($("switch-to-nanokvm"), () => __clickSwitchToNanoKvmButton(true));

		__initSshSwitch($("ssh-switch"));
		tools.el.setOnClick($("ssh-switch"), () => __clickSshSwitch($("ssh-switch")), false);
		__initMdnsSwitch($("mdns-switch"));
		tools.el.setOnClick($("mdns-switch"), () => __clickMdnsSwitch($("mdns-switch")), false);
		__initLoopOutSwitch($("loop-out-switch"));
		tools.el.setOnClick($("loop-out-switch"), () => __clickLoopOutSwitch($("loop-out-switch")), false);

		for (let ch in model.scheme.outputs) {
			for (let el of $$(`__gpio-switch-${ch}`)) {
				tools.el.setOnClick(el, tools.partial(__switchChannel, el));
			}
			for (let el of $$(`__gpio-button-${ch}`)) {
				tools.el.setOnClick(el, tools.partial(__pulseChannel, el));
			}
		}

		tools.feature.setEnabled($("v3-usb-breaker"), ("__v3_usb_breaker__" in model.scheme.outputs));
		tools.feature.setEnabled($("v4-locator"), ("__v4_locator__" in model.scheme.outputs));
		tools.feature.setEnabled($("system-tool-wol"), ("__wol__" in model.scheme.outputs));
	};

	var __createItem = function(item) {
		if (item.type === "label") {
			// User may want to use HTML in the text so we don't perform escaping here.
			return `<span class="__gpio-label">${item.text}</span>`;

		} else if (item.type === "input") {
			let e_ch_class = tools.escape(`__gpio-led-${item.channel}`);
			let e_icon = tools.escape(`${ROOT_PREFIX}share/svg/led-circle.svg`);
			return `
				<img
					class="__gpio-led ${e_ch_class} inline-lamp-big led-gray"
					src="${e_icon}"
					data-gpio-color="${tools.escape(item.color)}"
				/>
			`;

		} else if (item.type === "output") {
			let controls = [];
			let e_ch = tools.escape(item.channel);
			let e_confirm = (item.confirm ? tools.escape("Are you sure you want to perform this action?") : "");
			if (item.scheme["switch"]) {
				let e_id = tools.escape(`__gpio-switch-${tools.makeRandomId()}`);
				let e_ch_class = tools.escape(`__gpio-switch-${item.channel}`);
				controls.push(`
					<td><div class="switch-box">
						<input
							disabled
							type="checkbox"
							id="${e_id}"
							class="__gpio-switch ${e_ch_class}"
							data-gpio-channel="${e_ch}"
							data-gpio-confirm="${e_confirm}"
						/>
						<label for="${e_id}">
							<span class="switch-inner"></span>
							<span class="switch"></span>
						</label>
					</div></td>
				`);
			}
			if (item.scheme.pulse.delay) {
				let e_ch_class = tools.escape(`__gpio-button-${item.channel}`);
				controls.push(`
					<td><button
						disabled
						class="__gpio-button ${e_ch_class}"
						${item.hide ? "data-wm-menu-force-hide" : ""}
						data-gpio-channel="${e_ch}"
						data-gpio-confirm="${e_confirm}"
					>
						${(item.hide ? "&bull; " : "") + tools.escape(item.text)}
					</button></td>
				`);
			}
			return `<table><tr>${controls.join("<td>&nbsp;&nbsp;&nbsp;</td>")}</tr></table>`;
		}

		return "";
	};

	var __setLedState = function(el, on) {
		let color = el.getAttribute("data-gpio-color");
		if (on) {
			el.classList.add(`led-${color}`);
			el.classList.remove("led-gray");
		} else {
			el.classList.add("led-gray");
			el.classList.remove(`led-${color}`);
		}
	};

	var __switchChannel = function(el) {
		let ch = el.getAttribute("data-gpio-channel");
		let confirm = el.getAttribute("data-gpio-confirm");
		let to = (el.checked ? "1" : "0");
		if (to === "0" && el.hasAttribute("data-gpio-confirm-off")) {
			confirm = el.getAttribute("data-gpio-confirm-off");
		}
		let act = () => {
			__sendPost("api/gpio/switch", {"channel": ch, "state": to});
			__recorder.recordGpioSwitchEvent(ch, to);
		};
		if (confirm) {
			wm.confirm(tools.escape(confirm)).then(function(ok) {
				if (ok) {
					act();
				}
			});
		} else {
			act();
		}
	};

	var __pulseChannel = function(el) {
		let ch = el.getAttribute("data-gpio-channel");
		let confirm = el.getAttribute("data-gpio-confirm");
		let act = () => {
			__sendPost("api/gpio/pulse", {"channel": ch});
			__recorder.recordGpioPulseEvent(ch);
		};
		if (confirm) {
			wm.confirm(tools.escape(confirm)).then(function(ok) {
				if (ok) {
					act();
				}
			});
		} else {
			act();
		}
	};

	var __sendPost = function(url, params) {
		tools.httpPost(url, params, function(http) {
			if (http.status === 409) {
				wm.error("Performing another operation for this GPIO channel.<br>Please try again later.");
			} else if (http.status !== 200) {
				wm.error("GPIO error", http.responseText);
			}
		});
	};

	var __clickResetHDMIButton = function(reset_hdmi) {
		wm.confirm(`Are you sure you want to reset HDMI?`).then(function(ok) {
			if (ok) {
				tools.httpPost("api/nanokvm/reset_hdmi", {"reset_hdmi": reset_hdmi}, function(http) {
					if (http.status !== 200) {
						wm.error("Can't reset HDMI", http.responseText);
					}
				});
			}
		});
	};

	var __clickSwitchToNanoKvmButton = function(switch_to_nanokvm) {
		wm.confirm(`Are you sure you want to switch to NanoKVM? <br> Warning! This will reboot the system.`).then(function(ok) {
			if (ok) {
				tools.httpPost("api/nanokvm/switch_to_nanokvm", {"switch_to_nanokvm": switch_to_nanokvm}, function(http) {
					if (http.status !== 200) {
						wm.error("Can't switch to NanoKVM", http.responseText);
					}
				});
			}
		});
	};

	var __initSshSwitch = function(el) {
		tools.httpPost("api/nanokvm/ssh_status", {}, function(http) {
			if (http.status === 200) {
				try {
					let response = JSON.parse(http.responseText);
					if (response.result && response.result.active) {
						el.checked = true;
					} else {
						el.checked = false;
					}
				} catch (e) {
					console.error("Failed to parse SSH status response:", e);
				}
			} else {
				console.error("Failed to get SSH status:", http.responseText);
			}
		});
	};

	var __clickSshSwitch = function(el) {
		let to = (el.checked ? "1" : "0");
		console.log("SSH switch: " + to);
		tools.httpPost("api/nanokvm/ssh_switch", {"state": to}, function(http) {
			if (http.status !== 200) {
				el.checked = !el.checked;
				wm.error("SSH switch error", http.responseText);
			}
		});
	};

	var __initMdnsSwitch = function(el) {
		tools.httpPost("api/nanokvm/mdns_status", {}, function(http) {
			if (http.status === 200) {
				try {
					let response = JSON.parse(http.responseText);
					if (response.result && response.result.active) {
						el.checked = true;
					} else {
						el.checked = false;
					}
				} catch (e) {
					console.error("Failed to parse mDNS status response:", e);
				}
			} else {
				console.error("Failed to get mDNS status:", http.responseText);
			}
		});
	};

	var __clickMdnsSwitch = function(el) {
		let to = (el.checked ? "1" : "0");
		console.log("mDNS switch: " + to);
		tools.httpPost("api/nanokvm/mdns_switch", {"state": to}, function(http) {
			if (http.status !== 200) {
				el.checked = !el.checked;
				wm.error("mDNS switch error", http.responseText);
			}
		});
	};

	var __initLoopOutSwitch = function(el) {
		tools.httpPost("api/nanokvm/loop_out_status", {}, function(http) {
			if (http.status === 200) {
				try {
					let response = JSON.parse(http.responseText);
					if (response.result && response.result.active) {
						el.checked = true;
					} else {
						el.checked = false;
					}
				} catch (e) {
					console.error("Failed to parse loop out status response:", e);
				}
			} else {
				console.error("Failed to get loop out status:", http.responseText);
			}
		});
	};

	var __clickLoopOutSwitch = function(el) {
		let to = (el.checked ? "1" : "0");
		console.log("Loop Out switch: " + to);
		tools.httpPost("api/nanokvm/loop_out_switch", {"state": to}, function(http) {
			if (http.status !== 200) {
				el.checked = !el.checked;
				wm.error("Loop Out switch error", http.responseText);
			}
		});
	};
}
