from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape


@dataclass(frozen=True)
class BranchDefinition:
    """定义二级分组及其叶子模块。"""

    title: str
    modules: list[str]


@dataclass(frozen=True)
class LayoutConfiguration:
    """集中管理图形布局参数，便于后续微调样式。"""

    canvas_margin: int = 48
    root_box_width: int = 420
    root_box_height: int = 88
    branch_box_width: int = 176
    branch_box_height: int = 64
    leaf_box_width: int = 82
    leaf_box_height: int = 282
    leaf_box_gap: int = 28
    branch_group_gap: int = 170
    root_box_top: int = 38
    branch_box_top: int = 182
    leaf_box_top: int = 332
    root_to_branch_line_gap: int = 42
    branch_to_leaf_line_gap: int = 36
    stroke_width: float = 2.2
    box_fill_color: str = "#FFFFFF"
    line_color: str = "#222222"
    text_color: str = "#111111"
    title_font_size: int = 28
    branch_font_size: int = 18
    leaf_font_size: int = 26
    leaf_line_height: int = 36


def build_mes_diagram_branches() -> list[BranchDefinition]:
    """根据 wiki 的模块分析结果，整理出用于展示的功能分组。"""

    return [
        BranchDefinition(
            title="现场端",
            modules=[
                "条码应用",
                "生产任务",
                "工序派工",
                "生产报工",
                "质量检验",
                "异常安灯",
                "设备采集",
                "微信小程序",
            ],
        ),
        BranchDefinition(
            title="管理端",
            modules=[
                "生产订单",
                "工艺管理",
                "设备管理",
                "计件工资",
                "报表分析",
                "电子看板",
                "产品追溯",
                "接口集成",
            ],
        ),
    ]


def calculate_branch_group_width(branch_definition: BranchDefinition, layout_configuration: LayoutConfiguration) -> int:
    """计算一个二级分组占用的水平宽度。"""

    module_count = len(branch_definition.modules)
    if module_count == 0:
        return 0

    return (
        module_count * layout_configuration.leaf_box_width
        + (module_count - 1) * layout_configuration.leaf_box_gap
    )


def split_label_into_vertical_characters(label_text: str) -> list[str]:
    """将标签拆成逐字竖排形式，以贴近参考图的视觉效果。"""

    return [character for character in label_text if character.strip()]


def build_svg_header(
    canvas_width: int,
    canvas_height: int,
    layout_configuration: LayoutConfiguration,
) -> str:
    """生成 SVG 头部与公共样式。"""

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{canvas_width}" height="{canvas_height}" viewBox="0 0 {canvas_width} {canvas_height}">
  <defs>
    <style>
      .diagram-line {{
        fill: none;
        stroke: {layout_configuration.line_color};
        stroke-width: {layout_configuration.stroke_width};
        shape-rendering: geometricPrecision;
      }}
      .diagram-box {{
        fill: {layout_configuration.box_fill_color};
        stroke: {layout_configuration.line_color};
        stroke-width: {layout_configuration.stroke_width};
      }}
      .title-text {{
        font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;
        font-size: {layout_configuration.title_font_size}px;
        font-weight: 700;
        fill: {layout_configuration.text_color};
      }}
      .branch-text {{
        font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;
        font-size: {layout_configuration.branch_font_size}px;
        font-weight: 700;
        fill: {layout_configuration.text_color};
      }}
      .leaf-text {{
        font-family: "Microsoft YaHei", "PingFang SC", "Noto Sans CJK SC", sans-serif;
        font-size: {layout_configuration.leaf_font_size}px;
        font-weight: 700;
        fill: {layout_configuration.text_color};
      }}
    </style>
  </defs>
  <rect x="0" y="0" width="{canvas_width}" height="{canvas_height}" fill="{layout_configuration.box_fill_color}"/>
'''


def build_rectangle_svg(x_position: float, y_position: float, width: float, height: float) -> str:
    """生成矩形节点。"""

    return (
        f'  <rect class="diagram-box" x="{x_position:.1f}" y="{y_position:.1f}" '
        f'width="{width:.1f}" height="{height:.1f}"/>'
    )


def build_centered_text_svg(
    x_center: float,
    y_center: float,
    label_text: str,
    css_class_name: str,
) -> str:
    """生成水平居中的文本。"""

    safe_label_text = escape(label_text)
    return (
        f'  <text class="{css_class_name}" x="{x_center:.1f}" y="{y_center:.1f}" '
        f'text-anchor="middle" dominant-baseline="middle">{safe_label_text}</text>'
    )


def build_vertical_text_svg(
    x_center: float,
    y_center: float,
    label_text: str,
    layout_configuration: LayoutConfiguration,
) -> str:
    """生成逐字竖排文本。"""

    vertical_characters = split_label_into_vertical_characters(label_text)
    total_text_height = (len(vertical_characters) - 1) * layout_configuration.leaf_line_height
    start_y_position = y_center - total_text_height / 2

    text_lines = [
        f'  <text class="leaf-text" x="{x_center:.1f}" y="{start_y_position:.1f}" '
        'text-anchor="middle" dominant-baseline="middle">'
    ]

    for index, character in enumerate(vertical_characters):
        safe_character = escape(character)
        if index == 0:
            text_lines.append(f'    <tspan x="{x_center:.1f}" dy="0">{safe_character}</tspan>')
        else:
            text_lines.append(
                f'    <tspan x="{x_center:.1f}" dy="{layout_configuration.leaf_line_height}">{safe_character}</tspan>'
            )

    text_lines.append("  </text>")
    return "\n".join(text_lines)


def build_line_svg(x1: float, y1: float, x2: float, y2: float) -> str:
    """生成连接线。"""

    return (
        f'  <line class="diagram-line" x1="{x1:.1f}" y1="{y1:.1f}" '
        f'x2="{x2:.1f}" y2="{y2:.1f}"/>'
    )


def build_branch_svg(
    branch_definition: BranchDefinition,
    group_start_x_position: float,
    layout_configuration: LayoutConfiguration,
) -> tuple[list[str], float, list[float]]:
    """生成单个分组的节点和连接线，并返回分组中心与叶子中心点。"""

    svg_fragments: list[str] = []
    group_width = calculate_branch_group_width(branch_definition, layout_configuration)
    group_center_x_position = group_start_x_position + group_width / 2

    branch_box_x_position = group_center_x_position - layout_configuration.branch_box_width / 2
    branch_box_y_position = layout_configuration.branch_box_top

    svg_fragments.append(
        build_rectangle_svg(
            branch_box_x_position,
            branch_box_y_position,
            layout_configuration.branch_box_width,
            layout_configuration.branch_box_height,
        )
    )
    svg_fragments.append(
        build_centered_text_svg(
            group_center_x_position,
            branch_box_y_position + layout_configuration.branch_box_height / 2,
            branch_definition.title,
            "branch-text",
        )
    )

    leaf_center_x_positions: list[float] = []
    current_leaf_x_position = group_start_x_position

    for module_name in branch_definition.modules:
        svg_fragments.append(
            build_rectangle_svg(
                current_leaf_x_position,
                layout_configuration.leaf_box_top,
                layout_configuration.leaf_box_width,
                layout_configuration.leaf_box_height,
            )
        )

        leaf_center_x_position = current_leaf_x_position + layout_configuration.leaf_box_width / 2
        leaf_center_x_positions.append(leaf_center_x_position)

        svg_fragments.append(
            build_vertical_text_svg(
                leaf_center_x_position,
                layout_configuration.leaf_box_top + layout_configuration.leaf_box_height / 2,
                module_name,
                layout_configuration,
            )
        )

        current_leaf_x_position += layout_configuration.leaf_box_width + layout_configuration.leaf_box_gap

    branch_to_leaf_horizontal_y_position = (
        branch_box_y_position + layout_configuration.branch_box_height + layout_configuration.branch_to_leaf_line_gap
    )

    svg_fragments.append(
        build_line_svg(
            group_center_x_position,
            branch_box_y_position + layout_configuration.branch_box_height,
            group_center_x_position,
            branch_to_leaf_horizontal_y_position,
        )
    )
    svg_fragments.append(
        build_line_svg(
            leaf_center_x_positions[0],
            branch_to_leaf_horizontal_y_position,
            leaf_center_x_positions[-1],
            branch_to_leaf_horizontal_y_position,
        )
    )

    for leaf_center_x_position in leaf_center_x_positions:
        svg_fragments.append(
            build_line_svg(
                leaf_center_x_position,
                branch_to_leaf_horizontal_y_position,
                leaf_center_x_position,
                layout_configuration.leaf_box_top,
            )
        )

    return svg_fragments, group_center_x_position, leaf_center_x_positions


def build_diagram_svg(root_title: str, branch_definitions: Iterable[BranchDefinition]) -> str:
    """生成完整 SVG 内容。"""

    layout_configuration = LayoutConfiguration()
    branches = list(branch_definitions)
    if len(branches) != 2:
        raise ValueError("当前图形模板固定为两个二级分组。")

    left_group_width = calculate_branch_group_width(branches[0], layout_configuration)
    right_group_width = calculate_branch_group_width(branches[1], layout_configuration)

    canvas_width = (
        layout_configuration.canvas_margin * 2
        + left_group_width
        + right_group_width
        + layout_configuration.branch_group_gap
    )
    canvas_height = layout_configuration.leaf_box_top + layout_configuration.leaf_box_height + 56

    root_x_position = (canvas_width - layout_configuration.root_box_width) / 2
    root_center_x_position = canvas_width / 2
    root_center_y_position = layout_configuration.root_box_top + layout_configuration.root_box_height / 2

    left_group_start_x_position = layout_configuration.canvas_margin
    right_group_start_x_position = (
        layout_configuration.canvas_margin + left_group_width + layout_configuration.branch_group_gap
    )

    svg_fragments: list[str] = [
        build_svg_header(canvas_width, canvas_height, layout_configuration)
    ]

    svg_fragments.append(
        build_rectangle_svg(
            root_x_position,
            layout_configuration.root_box_top,
            layout_configuration.root_box_width,
            layout_configuration.root_box_height,
        )
    )
    svg_fragments.append(
        build_centered_text_svg(
            root_center_x_position,
            root_center_y_position,
            root_title,
            "title-text",
        )
    )

    left_branch_fragments, left_branch_center_x_position, _ = build_branch_svg(
        branches[0],
        left_group_start_x_position,
        layout_configuration,
    )
    right_branch_fragments, right_branch_center_x_position, _ = build_branch_svg(
        branches[1],
        right_group_start_x_position,
        layout_configuration,
    )

    root_to_branch_horizontal_y_position = (
        layout_configuration.root_box_top
        + layout_configuration.root_box_height
        + layout_configuration.root_to_branch_line_gap
    )

    svg_fragments.append(
        build_line_svg(
            root_center_x_position,
            layout_configuration.root_box_top + layout_configuration.root_box_height,
            root_center_x_position,
            root_to_branch_horizontal_y_position,
        )
    )
    svg_fragments.append(
        build_line_svg(
            left_branch_center_x_position,
            root_to_branch_horizontal_y_position,
            right_branch_center_x_position,
            root_to_branch_horizontal_y_position,
        )
    )
    svg_fragments.append(
        build_line_svg(
            left_branch_center_x_position,
            root_to_branch_horizontal_y_position,
            left_branch_center_x_position,
            layout_configuration.branch_box_top,
        )
    )
    svg_fragments.append(
        build_line_svg(
            right_branch_center_x_position,
            root_to_branch_horizontal_y_position,
            right_branch_center_x_position,
            layout_configuration.branch_box_top,
        )
    )

    svg_fragments.extend(left_branch_fragments)
    svg_fragments.extend(right_branch_fragments)
    svg_fragments.append("</svg>")

    return "\n".join(svg_fragments)


def write_svg_file(output_file_path: Path, svg_content: str) -> None:
    """将 SVG 内容写入目标文件。"""

    output_file_path.write_text(svg_content, encoding="utf-8")


def main() -> None:
    """生成基于 wiki 模块整理的 MES 功能架构图。"""

    script_directory = Path(__file__).resolve().parent
    output_file_path = script_directory / "mes_system_module_diagram.svg"
    root_title = "羽毛球 MES 系统"
    branch_definitions = build_mes_diagram_branches()
    svg_content = build_diagram_svg(root_title, branch_definitions)

    write_svg_file(output_file_path, svg_content)
    print(f"已生成结构图：{output_file_path}")


if __name__ == "__main__":
    main()
