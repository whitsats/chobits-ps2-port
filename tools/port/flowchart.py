"""Generate Chobits-specific 3-tab WebGAL flowchart data."""

from __future__ import annotations

import json
from pathlib import Path


def _node(
    node_id: str,
    label: str,
    scene: str,
    *,
    kind: str = "event",
    is_root: bool = False,
) -> dict:
    data: dict[str, object] = {
        "label": label,
        "sceneName": scene,
    }
    if is_root:
        data["isRoot"] = True
    return {
        "id": node_id,
        "type": kind,
        "data": data,
    }


def _edges(*pairs: tuple[str, str]) -> list[dict[str, str]]:
    return [{"id": f"e-{src}-{dst}", "source": src, "target": dst} for src, dst in pairs]


def build_flowchart() -> dict:
    main_nodes = [
        _node("day_0401", "4月1日 · 东京初遇", "L_S_01_0401_00.txt", kind="root", is_root=True),
        _node("day_0401_wake", "4月1日 · 小唧苏醒", "L_S_01_0401_24.txt", kind="chapter"),
        _node("day_0402", "4月2日 · 初次对话", "L_S_01_0402_00.txt", kind="chapter"),
        _node("day_0403", "4月3日 · 拜访稔家", "L_S_01_0403_00.txt"),
        _node("day_0403_b", "4月4日 · 稔家补访 A", "L_S_01_0403_00B.txt"),
        _node("day_0403_c", "4月5日 · 稔家补访 B", "L_S_01_0403_00C.txt"),
        _node("day_0404", "4月4日 · 日比谷来访", "L_S_01_0404_00.txt"),
        _node("day_0405", "4月5日 · 学会问候", "L_S_01_0405_00.txt"),
        _node("day_0415_00", "4月15日 · 预备校入学 A", "L_S_01_0415_00.txt"),
        _node("day_0415", "4月15日 · 预备校生活", "L_S_01_0415_01.txt"),
        _node("day_0422", "4月22日 · 内衣大冒险", "L_S_01_0422.txt"),
        _node("day_0423", "4月23日 · 唧的口癖", "L_S_01_0423.txt"),
        _node("day_0423r", "4月24日 · 新保登场", "L_S_01_0423R.txt"),
        _node("day_0424", "4月24日 · 同居日常", "L_S_01_0424.txt"),
        _node("day_0509_start", "5月9日 · 打工线索", "L_S_01_0509_START.txt"),
        _node("day_0509", "5月9日 · 在家工作风波", "L_S_01_0509.txt", kind="chapter"),
        _node("day_0524", "5月24日 · 新保来访", "L_S_01_0524.txt"),
        _node("day_0525", "5月25日 · 小唧出门", "L_S_01_0525.txt"),
        _node("day_0529", "5月29日 · 绘本的秘密", "L_S_01_0529.txt"),
        _node("day_0529x", "绘本后续 · 空镇独白", "L_S_01_0529X.txt"),
        _node("day_0611", "6月11日 · 雨季与绘本", "L_S_01_0611.txt", kind="chapter"),
        _node("day_0612", "6月12日 · 找回小唧", "L_S_01_0612.txt"),
        _node("day_0623", "6月23日 · 蛋糕店奇遇", "L_S_01_0623.txt"),
        _node("day_0624", "6月24日 · 植田的过去", "L_S_01_0624.txt"),
        _node("day_0625", "6月25日 · 蛋糕店试工", "L_S_01_0625.txt"),
        _node("day_0711", "7月11日 · 盛夏的开始", "L_S_01_0711.txt", kind="chapter"),
        _node("day_0712", "7月12日 · 泳装与海", "L_S_01_0712.txt"),
        _node("day_0715", "7月15日 · 夏日约定", "L_S_01_0715.txt"),
        _node("day_0720", "7月20日 · 海滨旅行", "L_S_01_0720.txt"),
        _node("day_0721", "7月21日 · 别墅之夜", "L_S_01_0721.txt"),
        _node("day_0802", "8月2日 · 清水老师来电", "L_S_01_0802.txt", kind="chapter"),
        _node("day_0816", "8月16日 · 夏夜烟火", "L_S_01_0816.txt"),
        _node("day_0817", "8月17日 · 海边清晨", "L_S_01_0817.txt"),
        _node("day_0818", "8月18日 · 盛夏归途", "L_S_01_0818.txt"),
        _node("day_0829", "8月29日 · 夏末心事", "L_S_01_0829.txt"),
        _node("day_0830", "8月30日 · 裕美的心意", "L_S_01_0830.txt"),
        _node("day_0831", "8月31日 · 暑假尾声", "L_S_01_0831.txt"),
        _node("day_0912", "9月12日 · 秘密程序", "L_S_01_0912.txt", kind="chapter"),
        _node("day_1006", "10月6日 · 暗潮涌动", "L_S_01_1006.txt", kind="chapter"),
        _node("day_1007", "10月7日 · 神秘黑衣人", "L_S_01_1007.txt"),
        _node("day_1008", "10月8日 · 失踪之夜", "L_S_01_1008.txt"),
        _node("day_1009", "10月9日 · 寻找失踪的小唧", "L_S_01_1009.txt"),
        _node("day_1010", "10月10日 · 龙宫岛事件", "L_S_01_1010.txt"),
        _node("day_1023", "10月23日 · 重回公寓", "L_S_01_1023.txt"),
        _node("day_1024", "10月24日 · 千岁的守护", "L_S_01_1024.txt"),
        _node("day_1104", "11月4日 · 暴风雨前夕", "L_S_01_1104.txt", kind="chapter"),
        _node("day_1105", "11月5日 · 稔的调查", "L_S_01_1105.txt"),
        _node("day_1108", "11月8日 · 月夜问答", "L_S_01_1108.txt"),
        _node("day_1111", "11月11日 · 前夜对谈", "L_S_01_1111.txt"),
        _node("day_1113", "11月13日 · 芙蕾雅之谜", "L_S_01_1113.txt"),
        _node("day_1114", "11月14日 · Chobits 抉择", "L_S_01_1114.txt", kind="branch"),
        _node("main_true", "11月14日 · 主线真结局", "L_S_01_1114B_00BB.txt", kind="ending"),
        _node("main_cont", "11月17日 · 走向来年考季", "L_S_01_1117.txt", kind="chapter"),
        _node("day_sym", "日常 · 唧的词汇学习", "L_S_01_SYM_W1.txt"),
        _node("day_ttt", "月初 · 季节短剧", "L_S_01_TTT.txt"),
        _node("day_mmm", "月末 · 小唧成长回访", "L_S_01_MMM3.txt"),
    ]
    main_edges = _edges(
        ("day_0401", "day_0401_wake"),
        ("day_0401_wake", "day_0402"),
        ("day_0402", "day_0403"),
        ("day_0402", "day_0404"),
        ("day_0402", "day_0405"),
        ("day_0403", "day_0403_b"),
        ("day_0403_b", "day_0403_c"),
        ("day_0403", "day_0415_00"),
        ("day_0403_c", "day_0415_00"),
        ("day_0404", "day_0415"),
        ("day_0405", "day_0415"),
        ("day_0415_00", "day_0415"),
        ("day_0415", "day_0422"),
        ("day_0422", "day_0423"),
        ("day_0423", "day_0423r"),
        ("day_0423r", "day_0424"),
        ("day_0424", "day_0509_start"),
        ("day_0509_start", "day_0509"),
        ("day_0509", "day_0524"),
        ("day_0524", "day_0525"),
        ("day_0525", "day_0529"),
        ("day_0529", "day_0529x"),
        ("day_0529x", "day_0611"),
        ("day_0611", "day_0612"),
        ("day_0612", "day_0623"),
        ("day_0623", "day_0624"),
        ("day_0624", "day_0625"),
        ("day_0625", "day_0711"),
        ("day_0711", "day_0712"),
        ("day_0712", "day_0715"),
        ("day_0715", "day_0720"),
        ("day_0720", "day_0721"),
        ("day_0721", "day_0802"),
        ("day_0802", "day_0816"),
        ("day_0816", "day_0817"),
        ("day_0817", "day_0818"),
        ("day_0818", "day_0829"),
        ("day_0829", "day_0830"),
        ("day_0830", "day_0831"),
        ("day_0831", "day_0912"),
        ("day_0912", "day_1006"),
        ("day_1006", "day_1007"),
        ("day_1007", "day_1008"),
        ("day_1008", "day_1009"),
        ("day_1009", "day_1010"),
        ("day_1010", "day_1023"),
        ("day_1023", "day_1024"),
        ("day_1024", "day_1104"),
        ("day_1104", "day_1105"),
        ("day_1105", "day_1108"),
        ("day_1108", "day_1111"),
        ("day_1111", "day_1113"),
        ("day_1113", "day_1114"),
        ("day_1114", "main_true"),
        ("day_1114", "main_cont"),
        ("day_0405", "day_sym"),
        ("day_0415", "day_ttt"),
        ("day_0509", "day_mmm"),
    )

    season_nodes = [
        _node("room_hub", "日常房间 · 小唧陪伴", "D_room.txt", kind="root", is_root=True),
        _node("weekly_slot", "每周排期 · 转轮日程", "W_plan.txt", kind="branch"),
        _node("chi_job", "日常 · 小唧打工", "L_S_00_300.txt"),
        _node("outing_map", "外出地图 · 东京街区", "D_out.txt", kind="branch"),
        _node("ev_0903", "9月3日 · 生日庆祝", "L_S_01_DGT.txt", kind="chapter"),
        _node("ev_1224", "12月24日 · 圣诞礼物", "L_S_01_1224.txt", kind="chapter"),
        _node("ev_0101", "1月1日 · 新年祈愿", "L_S_01_1301.txt", kind="chapter"),
        _node("ev_0214", "2月14日 · 情人节巧克力", "L_S_01_1414.txt", kind="chapter"),
    ]
    season_edges = _edges(
        ("room_hub", "weekly_slot"),
        ("weekly_slot", "chi_job"),
        ("room_hub", "outing_map"),
        ("room_hub", "ev_0903"),
        ("room_hub", "ev_1224"),
        ("ev_1224", "ev_0101"),
        ("ev_0101", "ev_0214"),
    )

    ending_nodes = [
        _node("end_gate", "11月14日 · 命运抉择", "L_S_01_1114.txt", kind="root", is_root=True),
        _node("end_15", "主线真结局 · 只属于你", "L_S_01_1114B_00BB.txt", kind="ending"),
        _node("end_exam", "2月4日 · 大学入学考试", "L_S_08_501.txt", kind="branch"),
        _node("end_exam_a", "考场奋战 · 合格路线", "L_S_08_502A.txt"),
        _node("end_exam_b", "考场失利 · 备选路线", "L_S_08_502B.txt"),
        _node("end_post", "2月20日 · 放榜与未来", "L_S_08_503.txt", kind="branch"),
        _node("end_sel_pass", "升学路线判定", "L_S_08_997.txt", kind="branch"),
        _node("end_sel_life", "日常路线判定", "L_S_08_998.txt", kind="branch"),
        _node("end_00", "啊～张嘴", "L_S_08_000.txt", kind="ending"),
        _node("end_01", "歌姬", "L_S_08_001.txt", kind="ending"),
        _node("end_02", "料理电脑人", "L_S_08_002.txt", kind="ending"),
        _node("end_03", "诺贝尔物理学奖", "L_S_08_003.txt", kind="ending"),
        _node("end_04", "明镜止水", "L_S_08_004.txt", kind="ending"),
        _node("end_05", "肌肉 No.1！", "L_S_08_005.txt", kind="ending"),
        _node("end_06", "我的老师", "L_S_08_006.txt", kind="ending"),
        _node("end_07", "表演时间！", "L_S_08_007.txt", kind="ending"),
        _node("end_08", "幸福婚礼", "L_S_08_008.txt", kind="ending"),
        _node("end_09", "招牌娘", "L_S_08_009.txt", kind="ending"),
        _node("end_10", "一起做早操", "L_S_08_010.txt", kind="ending"),
        _node("end_11", "二人时光", "L_S_08_011.txt", kind="ending"),
        _node("end_12", "小唧也来帮忙", "L_S_08_012.txt", kind="ending"),
        _node("end_13", "遥远的街道", "L_S_08_013.txt", kind="ending"),
        _node("end_14", "乡下生活", "L_S_08_014.txt", kind="ending"),
        _node("end_credits", "制作人员名单", "D_credits.txt", kind="chapter"),
    ]
    ending_edges = _edges(
        ("end_gate", "end_15"),
        ("end_gate", "end_exam"),
        ("end_15", "end_credits"),
        ("end_exam", "end_exam_a"),
        ("end_exam", "end_exam_b"),
        ("end_exam_a", "end_post"),
        ("end_exam_b", "end_post"),
        ("end_post", "end_sel_pass"),
        ("end_post", "end_sel_life"),
        ("end_sel_pass", "end_00"),
        ("end_sel_pass", "end_01"),
        ("end_sel_pass", "end_02"),
        ("end_sel_pass", "end_03"),
        ("end_sel_pass", "end_04"),
        ("end_sel_pass", "end_05"),
        ("end_sel_pass", "end_06"),
        ("end_sel_pass", "end_07"),
        ("end_sel_pass", "end_08"),
        ("end_sel_life", "end_08"),
        ("end_sel_life", "end_09"),
        ("end_sel_life", "end_10"),
        ("end_sel_life", "end_11"),
        ("end_sel_life", "end_12"),
        ("end_sel_life", "end_13"),
        ("end_sel_life", "end_14"),
        ("end_00", "end_credits"),
        ("end_01", "end_credits"),
        ("end_02", "end_credits"),
        ("end_03", "end_credits"),
        ("end_04", "end_credits"),
        ("end_05", "end_credits"),
        ("end_06", "end_credits"),
        ("end_07", "end_credits"),
        ("end_08", "end_credits"),
        ("end_09", "end_credits"),
        ("end_10", "end_credits"),
        ("end_11", "end_credits"),
        ("end_12", "end_credits"),
        ("end_13", "end_credits"),
        ("end_14", "end_credits"),
    )

    return {
        "snapshotRevision": "chobits-v1",
        "flowcharts": [
            {
                "id": "main",
                "name": "主线剧情",
                "type": "main",
                "nodes": main_nodes,
                "edges": main_edges,
            },
            {
                "id": "seasons",
                "name": "季节与日常",
                "type": "character",
                "nodes": season_nodes,
                "edges": season_edges,
            },
            {
                "id": "endings",
                "name": "全16结局路线",
                "type": "character",
                "nodes": ending_nodes,
                "edges": ending_edges,
            },
        ],
    }


def write_flowchart(game: Path) -> Path:
    data = build_flowchart()
    scene_dir = game / "scene"
    missing = [
        f"{chart['id']}/{node['id']}:{node['data']['sceneName']}"
        for chart in data["flowcharts"]
        for node in chart["nodes"]
        if not (scene_dir / node["data"]["sceneName"]).is_file()
    ]
    if missing:
        raise FileNotFoundError(f"Flowchart references missing scene files: {missing[:5]}")
    target = game / "flowchart.json"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return target
