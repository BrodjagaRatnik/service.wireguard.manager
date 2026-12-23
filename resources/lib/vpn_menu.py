""" LibreELEC ./resources/lib/vpn_menu.py """
import kodi_env
import os
import sys
import subprocess
from vpn_config import (
    PROVIDER_MAP,
    UI_BUFFER_DELAY_MENU,
)
from logger import log_message
import vpn_ops
from state_manager import get_file_path, get_active_vpn
from service_matcher import collect_custom_profile_names

try:
    import xbmc
    import xbmcgui
    HAS_KODI_UI = True
except ImportError:
    HAS_KODI_UI = False


def inject_lib_path():
    addon_path = kodi_env.ADDON_DIR
    lib_path = os.path.join(addon_path, "resources", "lib")
    if lib_path not in sys.path:
        sys.path.append(lib_path)


def show_menu(media_path, provider_index):
    inject_lib_path()

    try:
        if not kodi_env.get_addon_instance() or not HAS_KODI_UI:
            log_message("Menu Launcher: Environment missing Kodi UI abstractions. Execution stopped.", 2)
            return

        raw_state = get_active_vpn()
        active_name = raw_state.replace("_", " ").strip() if raw_state else None
        output = subprocess.check_output(["connmanctl", "services"], text=True)
        lines = output.splitlines()
        menu_items = []
        mapping = []

        p_data = PROVIDER_MAP.get(int(provider_index))
        title = f"{p_data['name']} Manager" if p_data else "VPN Manager"
        is_custom_provider = p_data is not None and "custom" in str(p_data.get("name", "")).lower()

        if active_name:
            label_dis = f"[B][COLOR white]DISCONNECT[/COLOR] [COLOR yellow]({active_name})[/COLOR][/B]"
            item_reset = xbmcgui.ListItem(label_dis)
            item_reset.setArt({"icon": os.path.join(media_path, "reset.png")})
            menu_items.append(item_reset)
            mapping.append("DISCONNECT")

        valid_prefixes = [p["name"] for p in PROVIDER_MAP.values()] + ["Manual", "custom"]
        custom_names = collect_custom_profile_names()

        for s in lines:
            parts = s.split()
            if not parts:
                continue
            sid = parts[-1]
            lowered_line = s.lower()
            provider_hit = any(term.lower() in lowered_line for term in valid_prefixes)
            custom_hit = sid.startswith("vpn_") and any(
                term.lower() in lowered_line for term in custom_names
            )
            if provider_hit or custom_hit:
                name_tokens = s.replace(sid, "").split()
                while name_tokens and name_tokens[0].startswith("*"):
                    name_tokens = name_tokens[1:]
                name = " ".join(name_tokens).replace("_", " ")
                is_active = (name == active_name)

                if is_active is True:
                    if active_name:
                        label = f"[B][COLOR ff00ff7f][CONNECTED][/COLOR] {name}[/B]"
                        icon_file = "vpn_on.png"
                        item = xbmcgui.ListItem(label)
                        item.setArt({"icon": os.path.join(media_path, icon_file)})
                        menu_items.append(item)
                        mapping.append((name, sid))
                else:
                    if not active_name:
                        label = f"[B][COLOR white]{name}[/COLOR][/B]"
                        icon_file = "vpn_off.png"
                        item = xbmcgui.ListItem(label)
                        item.setArt({"icon": os.path.join(media_path, icon_file)})
                        menu_items.append(item)
                        mapping.append((name, sid))

        if not active_name and not is_custom_provider:
            item_update = xbmcgui.ListItem("[B]Update, Regenerate [COLOR yellow]VPN Configs[/B][/COLOR]")
            item_update.setArt({"icon": os.path.join(media_path, "update.png")})
            menu_items.append(item_update)
            mapping.append("REGEN")

        choice = xbmcgui.Dialog().select(title, menu_items, useDetails=True)
        if choice >= 0:
            action = mapping[choice]

            if action == "DISCONNECT":
                vpn_ops.disconnect_vpn(silent=False, flush_dns=True)
                xbmc.sleep(UI_BUFFER_DELAY_MENU)
                show_menu(media_path, provider_index)

            elif action == "REGEN":
                from vpn_core import run_update
                if run_update() is True:
                    show_menu(media_path, provider_index)

            else:
                target_name, target_sid = action
                if active_name == target_name.replace("_", " ").strip():
                    return

                xbmcgui.Window(10000).setProperty("vpn_manual_session", "true")

                manual_path = get_file_path("manual")
                if manual_path is not None:
                    try:
                        with open(manual_path, "w") as f:
                            f.write(target_name)
                    except Exception as e:
                        log_message(f"Menu: Could not write manual flag: {e}", 2)

                xbmc.sleep(UI_BUFFER_DELAY_MENU)

                log_message(f"Menu: Manual connection requested for {target_name}", 1)
                vpn_ops.connect_vpn(target_name, target_sid)

    except Exception as e:
        err_msg = str(e)
        log_message(f"Menu Error Captured: {err_msg}", 3)

    finally:
        kodi_env.clear_script_globals()
