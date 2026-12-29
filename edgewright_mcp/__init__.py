"""EdgeWright MCP core package: blueprint verification, LCEDA Pro bridge, transactions, and studio UI."""

from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parent
JS_DIR = PACKAGE_ROOT / "lceda_js"
UI_HTML = PACKAGE_ROOT / "ui" / "studio.html"

AVAILABLE_MODULES = {
    "embedded": {
        "title": "MCU 引脚与制造协同",
        "description": "MCU 可复用引脚最少交叉求解、固件引脚头文件/自检模板导出、基础库/扩展库统计与 CPL 贴片角度核对。",
    },
    "power-analog": {
        "title": "电源模拟核算与双层板",
        "description": "手册引脚表双通道核对、IPC-7351 焊盘计算、容差区间核算（含 MLCC 偏压折算）、ngspice 仿真与 2 层板成簇排布。",
    },
    "highspeed-hdi": {
        "title": "多层车道规划与制造预检",
        "description": "窄通道截面车道表生成、过孔预算核查、网格扇出与成组 45° 走线、TraceSurgeon 局部重布接口及多层工艺预检。",
    },
}
