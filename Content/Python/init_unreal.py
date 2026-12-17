"""Adds Tools > OpenTide > Build shore example to the editor (MIT)."""
import unreal


def _menu():
    menus = unreal.ToolMenus.get(); tools = menus.find_menu("LevelEditor.MainMenu.Tools")
    if not tools: return
    sub = tools.add_sub_menu("OpenTide", "Programming", "OpenTideMenu", "OpenTide", "OpenTide water kit")
    e = unreal.ToolMenuEntry(name="OpenTideShoreExample", type=unreal.MultiBlockType.MENU_ENTRY)
    e.set_label("Build shore example"); e.set_tool_tip("Builds the shore water, a beach level, a 20 s sequence and a render preset in /Game/OpenTide/Shore")
    e.set_string_command(unreal.ToolMenuStringCommandType.PYTHON, "", "import opentide.shore as s; s.build_example()")
    sub.add_menu_entry("Shore", e); menus.refresh_all_widgets()


try: _menu()
except Exception as err: unreal.log_warning("OpenTide menu not added: " + repr(err))
