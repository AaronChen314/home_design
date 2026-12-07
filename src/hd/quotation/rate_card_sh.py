"""Shanghai 2026 3-tier residential renovation rate card (51 canonical rate keys)."""

from __future__ import annotations

import json
from pathlib import Path

from hd.quotation.models import QuotePillar, QuoteTier, RateEntry, TierPriceTriplet

TripletTuple = tuple[float, float, float]
NoteTriplet = tuple[str, str, str]
RawRateRow = tuple[
    str, QuotePillar, str, str, str, TripletTuple, TripletTuple, TripletTuple, NoteTriplet
]

_SH_2026_ROWS: tuple[RawRateRow, ...] = (
    # --- Pillar 1: Hardscape (1..16) ---
    ("hs_wall_demo", "hardscape", "拆砌工程", "墙体拆除及建渣袋装清运", "㎡", (65, 15, 0), (75, 18, 0), (85, 20, 0),
     ("人工机械破拆+编织袋装运至物业指定堆放点", "静力切割弹线拆除+防尘遮蔽+袋装外运", "无尘水钻静力切割+承重交界防裂处理+专车清运")),
    ("hs_wall_new", "hardscape", "拆砌工程", "新建轻质砖隔墙含拉结筋双面挂网抹灰", "㎡", (120, 88, 0), (135, 105, 0), (155, 125, 0),
     ("蒸压加气轻质砖+植筋胶拉结筋+镀锌钢丝网抹灰", "高强加气砖+双排植筋+混凝土止水反坎+双面全挂网", "隔音加气砌块+顶部斜砌发泡填充+双层耐碱玻纤网精找平")),
    ("hs_mep_plumb_elec", "hardscape", "水电暖通基装", "全屋水电隐蔽工程改造[熊猫电线+伟星抗菌管]", "㎡", (165, 125, 0), (205, 155, 0), (260, 200, 0),
     ("上海熊猫BV阻燃线+伟星PPR冷热水管+中财阻燃线管", "熊猫低烟无卤线+伟星双层抗菌PPR大循环+施耐德配电箱", "熊猫低烟无卤线+伟星不锈钢覆塑管全屋活水回水+静音排水管")),
    ("hs_floor_leveling", "hardscape", "泥瓦防水工程", "干区地面水泥砂浆/自流平精找平", "㎡", (26, 28, 0), (32, 36, 0), (40, 48, 0),
     ("海螺32.5R水泥黄砂干硬性砂浆2m靠尺误差≤3mm", "界面剂拉毛+石膏基底层+德高自流平精找平误差≤2mm", "亚地斯/马贝进口界面剂+高强纤维自流平激光冲筋误差≤1.5mm")),
    ("hs_waterproof", "hardscape", "泥瓦防水工程", "厨卫双组份柔性防水及48h闭水试验", "㎡", (30, 38, 0), (35, 50, 0), (42, 68, 0),
     ("东方雨虹墙刚地柔双组份涂刷+管根堵漏王+48h闭水", "德高K11柔韧型防水三遍十字交叉涂刷+止水门槛石坝", "马贝/西卡进口柔性防水体系+阴角涤纶布加强+72h闭水验收")),
    ("hs_wall_ceil_putty", "hardscape", "墙顶基层工程", "墙顶面冲筋找平批嵌耐水腻子挂网打磨", "㎡", (32, 20, 0), (38, 24, 0), (48, 32, 0),
     ("美巢墙锢+阴阳角条顺直+美巢易呱平耐水腻子两遍打磨", "圣戈班石膏冲筋找平+全屋玻纤网防裂+美巢耐水腻子强光打磨", "激光垂准全冲筋误差≤1.5mm+圣戈班底层+美巢800JJ三遍无尘精磨")),
    ("hs_ceil_paint", "hardscape", "墙顶饰面工程", "顶面环保净味防霉乳胶漆一底两面", "㎡", (18, 6, 18), (22, 8, 28), (28, 10, 45),
     ("立邦净味五合一防霉顶面漆一底两面滚涂", "多乐士森呼吸淳零/佐敦Lady防霉哑光顶漆一底两面", "本杰明摩尔/芬琳皇冠约克超哑光零VOC防霉顶漆无气喷涂")),
    ("hs_wall_finish", "hardscape", "墙顶饰面工程", "干区墙面饰面[乳胶漆/莱姆石艺术漆/进口微水泥]", "㎡", (20, 6, 22), (55, 22, 128), (95, 35, 250),
     ("多乐士金装净味乳胶漆精确调色一底两面", "瓦科/卡百利老钱风暖米灰莱姆石肌理艺术漆多道批刮罩面", "西慕/Topciment西班牙原装进口双组份微水泥四道批刮防污罩面")),
    ("hs_ceil_gypsum_coffer", "hardscape", "吊顶木作工程", "双眼皮叠级圣戈班轻钢龙骨双层石膏板造型吊顶", "㎡", (95, 68, 0), (115, 85, 0), (145, 110, 0),
     ("国标轻钢龙骨+单层圣戈班石膏板+转角L型整板防裂", "圣戈班杰科全套重型龙骨+欧松板打底+双层石膏板错缝V型槽", "圣戈班加厚减振龙骨+阻燃欧松板满铺+双层高密石膏板圆弧藻井工艺")),
    ("hs_ceil_wet_flat", "hardscape", "吊顶木作工程", "厨卫防潮石膏板/蜂窝铝板平顶吊顶", "㎡", (78, 62, 0), (92, 76, 0), (115, 105, 0),
     ("轻钢龙骨+耐水防潮石膏板/300×600哑光铝扣板", "圣戈班耐水防潮石膏板防水腻子抗裂体系+检修口隐形收边", "友邦/奥普大板氟碳喷涂蜂窝铝板无框极窄收口平顶")),
    ("hs_ceil_cove_trough", "hardscape", "吊顶木作工程", "暗藏回光灯槽及遮光挡檐木作基层", "m", (50, 35, 0), (65, 45, 0), (85, 60, 0),
     ("阻燃多层板+石膏板反光槽含防漏光挡沿", "欧松板定型弧形漫反射回光槽+内壁批腻刷白柔光处理", "CNC定制圆弧漫反射回光灯槽+铝合金极窄收口条无眩光工艺")),
    ("hs_curtain_box", "hardscape", "吊顶木作工程", "隐形双轨加宽窗帘盒制作", "m", (45, 32, 0), (55, 40, 0), (70, 52, 0),
     ("200mm宽18mm阻燃板打底+石膏板封面窗帘盒", "220~250mm加宽欧松板承重底板+圣戈班石膏板齐顶隐形收口", "260mm预埋电动静音轨加厚欧松板基层+极窄金属收边条")),
    ("hs_tile_lay_floor", "hardscape", "泥瓦铺贴人工辅料", "湿区大板地砖薄贴人工辅料及环氧彩砂美缝", "㎡", (72, 36, 0), (110, 55, 0), (145, 75, 0),
     ("德高C1瓷砖胶铺贴+找平器调平+卓高真瓷胶美缝", "德高TTBII/C2大板柔性瓷砖胶双面刮浆薄贴+同色环氧彩砂平缝", "马贝C2TE进口柔性胶激光调平薄贴+马贝环氧彩砂无缝一体擦洗")),
    ("hs_tile_lay_wall", "hardscape", "泥瓦铺贴人工辅料", "湿区大板墙砖薄贴人工辅料含45°海棠角碰角", "㎡", (82, 38, 0), (122, 58, 0), (160, 78, 0),
     ("德高C1瓷砖胶+背胶薄贴+阳角金属收边/倒角", "德高C2S1大板胶双面揉压薄贴+阳角45°海棠角精磨+同色环氧彩砂", "马贝S1高弹胶薄贴+水刀45°海棠角微倒边+聚脲耐黄变纯哑光彩砂")),
    ("hs_pipe_wrap", "hardscape", "泥瓦防水工程", "排污立管阻尼隔音棉包裹及防潮砌筑封包", "根", (140, 110, 0), (175, 145, 0), (220, 180, 0),
     ("橡塑隔音棉缠绕+红砖/轻质砖砌筑抹灰封管", "丁基阻尼片+高密波峰吸音棉双层包裹+轻质砖挂网防潮砌封", "大白鲨止振阻尼毡+双层高密隔音毡扎带紧固+轻质砖检修暗门封包")),
    ("hs_protection_clean", "hardscape", "现场保护与保洁", "全屋成品保护膜铺贴、垃圾外运及精细开荒保洁", "㎡", (18, 10, 0), (24, 14, 0), (32, 18, 0),
     ("珍珠棉地面保护+门窗贴膜+完工基础开荒保洁", "PVC加厚缓冲地膜+阳角护条全覆盖+双次精细玻璃石材开荒保洁", "阻燃硬质蜂窝护板全地面满铺+阶段清扫+高端全屋高温蒸汽精保洁")),
    # --- Pillar 2: Main Material (17..34) ---
    ("mm_wood_parquet", "main_material", "地面主材", "干区实木复合/蜂蜜橡木编织拼花地板[含8%损耗及防潮垫铺装]", "㎡", (25, 10, 268), (35, 15, 470), (50, 20, 810),
     ("大自然/圣象ENF级三层实木复合橡木地板直铺+防潮静音垫", "书香门地/必美15mm蜂蜜橡木人字拼/编织拼实木复合地板悬浮精铺", "得高Quick-Step/Berti欧洲进口表板4mm法国橡木凡尔赛宫廷拼满胶铺装")),
    ("mm_skirting", "main_material", "地面主材", "实木烤漆/极窄收口踢脚线含安装", "m", (12, 4, 36), (15, 5, 58), (20, 8, 98),
     ("60mm高实木多层同色烤漆明装踢脚线无钉胶粘", "50mm高FAS级实木混油/烟熏木皮同色暗卡扣极窄踢脚线", "40mm嵌入式平墙铝合金/黄铜拉丝极窄内嵌收口踢脚线")),
    ("mm_wet_slab_tile", "main_material", "墙地砖主材", "湿区750×1500罗马洞石柔光大板砖[含10%损耗]", "㎡", (0, 0, 168), (0, 0, 298), (0, 0, 520),
     ("马可波罗/东鹏750×1500通体柔光仿洞石防滑大板砖", "简一/诺贝尔750×1500密缝连纹罗马洞石微模具质感柔光砖", "意大利马拉齐/Florim进口900×1800天然肌理通体洞石岩板大砖")),
    ("mm_threshold_stone", "main_material", "石材主材", "天然洞石/奢石过门石切磨安装", "樘", (35, 15, 130), (45, 20, 195), (60, 25, 335),
     ("20mm厚中国黑/灰木纹天然大理石湿贴防潮过门石", "20mm厚意大利罗马洞石/古堡灰天然大理石六面防护精磨过门石", "20mm厚天然冷翡翠/宝格丽奢石整切水刀拼花晶面抛光过门石")),
    ("mm_window_sill_stone", "main_material", "石材主材", "天然石材窗台板/飘窗台面磨双边安装", "m", (45, 20, 215), (55, 25, 300), (75, 30, 495),
     ("超白人造岗石/爵士白大理石含耳朵位磨双边安装", "意大利罗马洞石/温德姆灰天然大理石六面刷防护磨法式边", "巴西天然冷翡翠/鱼肚白奢石整板切磨法式圆弧边含镜面晶化护理")),
    ("mm_interior_door", "main_material", "门窗主材", "44mm加厚精雕静音木门含门套及拉丝黄铜磁吸执手锁", "樘", (180, 40, 1760), (220, 60, 3000), (300, 80, 4820),
     ("TATA/梦天44mm桥动力学实木复合门+T型密封条+静音磁吸锁", "霍尔茨/木里风48mm加厚胡桃木皮/混油造型门+三维暗铰链+黄铜磁吸锁", "木里木外同源高定50mm通顶极窄套原木复合静音门+意大利AGB磁吸锁+黄铜执手")),
    ("mm_sliding_glass_door", "main_material", "门窗主材", "极窄钛镁合金超白钢化玻璃移门含轨道阻尼", "㎡", (80, 20, 680), (100, 30, 1050), (140, 40, 1620),
     ("16mm极窄黑砂铝镁合金框+8mm钢化白玻+下滑轨缓冲", "德立/玫瑰岛2.0壁厚香槟金极窄吊趟无下轨+8mm超白长虹夹丝钢化玻璃", "奥珀/Raumplus德系嵌入式天地轴双向阻尼移门+10mm双层夹胶超白艺术玻璃")),
    ("mm_shower_enclosure", "main_material", "卫浴洁具主材", "三联动极窄防爆钢化玻璃淋浴隔断含挡水基石", "㎡", (90, 30, 660), (110, 40, 1000), (150, 50, 1480),
     ("朗斯/德立8mm汽车级钢化玻璃+304不锈钢黑钛边框+人造石基石", "德立轻定制304拉丝黄铜极窄三联动/L型隔断+超白玻双面易洁纳米镀膜", "玫瑰岛/许氏高定纯铜电镀拉丝金10mm超白夹胶防爆淋浴屏+同色洞石预埋下沉槽")),
    ("mm_fireplace_stone", "main_material", "奢石背景专项", "客厅通顶冷翡翠天然奢石壁炉造型含钢架干挂及3D雾化壁炉芯", "套", (1200, 600, 5000), (2400, 1000, 13400), (3800, 1500, 23500),
     ("岩板仿奢石壁炉外框+阻燃基层+1.0m嵌入式电子雾化壁炉芯", "镀锌方管龙骨干挂天然冷翡翠大理石法式线脚壁炉+1.2m智能3D水雾真火感壁炉芯", "整荒料对纹精雕巴西天然冷翡翠奢石立体壁炉套+进口Afire远程智控水雾壁炉芯")),
    ("mm_fluted_wall_panel", "main_material", "护墙背景专项", "烟熏胡桃木半圆弧真木格栅护墙板含欧松板基层", "㎡", (95, 45, 260), (135, 65, 580), (190, 90, 1100),
     ("9mm欧松板找平打底+科技木皮格栅生态护墙板挂装", "12mm鲁丽ENF欧松板调平+北美黑胡桃60丝厚天然真木皮CNC半圆弧格栅木饰面", "进口爱格欧松板隔音基层+FAS级烟熏尤加利/黑胡桃原木铣槽格栅开放漆手工擦色")),
    ("mm_toilet_unit", "main_material", "卫浴洁具主材", "现代一体陶瓷/智能冲水坐便器含法兰角阀安装", "套", (120, 30, 2530), (150, 40, 4490), (200, 50, 8550),
     ("箭牌/恒洁虹吸超漩静音一体智能坐便器含泡沫盾离座冲水", "科勒星朗/TOTO一体式即热除菌智能马桶含脚感翻圈及无水压限制增压", "杜拉维特SensoWash/TOTO诺锐斯特高端自动开合除臭紫外杀菌一体智能坐便器")),
    ("mm_basin_faucet_set", "main_material", "卫浴洁具主材", "嵌入式高釉陶瓷台下盆+三孔拉丝黄铜龙头及下水器", "套", (100, 20, 860), (130, 30, 1720), (180, 40, 3380),
     ("科勒/TOTO智洁方形陶瓷台下盆+全铜单把冷热面盆龙头", "科勒微晶亮釉台下盆+复古法式三孔分体拉丝黄铜冷热龙头及弹跳下水", "唯宝Villeroy&Boch进口台下盆+汉斯格雅雅生Axor拉丝黄铜三孔面盆龙头套装")),
    ("mm_shower_rain_set", "main_material", "卫浴洁具主材", "恒温雨淋花洒柱及手持喷枪花洒套装", "套", (120, 30, 1330), (150, 40, 2690), (200, 50, 5550),
     ("九牧/恒洁全铜恒温大顶喷明装淋浴花洒含增压手持喷枪", "汉斯格雅Crometta/高仪38℃精准恒温空气注入大顶喷雨淋花洒+拉丝金喷枪", "汉斯格雅Raindance境雨暗装预埋阀芯拉丝黄铜恒温大顶喷雨淋系统+妇洗喷枪")),
    ("mm_kitchen_sink_faucet", "main_material", "厨卫主材", "厨房手工大单槽台下盆+高抛抽拉黄铜龙头含下水组", "套", (120, 30, 1230), (150, 40, 2390), (200, 50, 4350),
     ("欧琳304不锈钢加厚防凝露手工大单槽+抽拉冷热龙头", "摩恩/铂浪高纳米蜂窝抗刮阶梯大单槽+高抛弹簧抽拉拉丝黄铜净水二合一龙头", "德国铂浪高Blanco花岗岩静音大单槽+汉斯格雅抽拉感应厨房龙头+防臭后置下水")),
    ("mm_downlight_cob", "main_material", "建筑照明与电气", "深杯防眩高显指(Ra≥95)COB射灯/筒灯含开孔安装", "盏", (20, 5, 63), (25, 5, 98), (35, 8, 195),
     ("雷士/欧普7W黑杯防眩Ra≥92全光谱COB射灯3000K/3500K", "西顿巴赫/企一7W~10W无边框预埋深防眩UGR<13高显指Ra≥97射灯", "VF/ERCO同级建筑光学微棱镜蜂窝防眩Ra≥98博物馆级调光COB射灯含DALI驱动")),
    ("mm_cove_led_strip", "main_material", "建筑照明与电气", "24V高显指无光斑COB漫反射灯带含硅胶套管及恒压电源", "m", (15, 5, 38), (18, 7, 60), (25, 10, 105),
     ("欧普24V低压高密2835柔性灯带+内置恒压变压器", "西顿/飞利浦24V无光斑480珠/m高显指Ra≥95硅胶COB灯带+明纬超薄静音电源", "欧司朗24V双色温智能调光COB柔性灯带+阳极氧化散热铝槽+明纬DALI调光电源")),
    ("mm_ac_linear_diffuser", "main_material", "建筑照明与电气", "中央空调定制加长极窄三叶片铝合金线性风口", "m", (35, 10, 155), (45, 15, 220), (60, 20, 340),
     ("ABS防结露加长双百叶出风/回风口定制喷涂", "加厚铝合金氟碳烤漆极窄边框黑内胆三叶片防结露线性风口", "石膏基无缝预埋隐形防结露纳米涂层超长一体线性风口含检修暗扣")),
    ("mm_switch_socket_pkg", "main_material", "建筑照明与电气", "拉丝黄铜/肤感极窄86型开关插座面板含底盒接线", "点位", (12, 8, 28), (15, 10, 53), (20, 12, 96),
     ("施耐德绎尚/西门子远景无边框哑光肤感86型面板", "罗格朗逸景/施耐德珍铂超薄拉丝黄铜/暖灰金属质感面板", "永诺JUNG/罗格朗Art系列纯黄铜实心拨杆复古面板及五孔USB快充插座")),
    # --- Pillar 3: Custom Millwork (35..51) ---
    ("mw_base_wardrobe", "millwork", "定制柜投影基价", "通顶掩门衣柜/储物高柜[ENF级18mm柜体+门板+基础五金]", "㎡", (90, 0, 990), (130, 0, 1550), (200, 0, 2480),
     ("兔宝宝ENF级18mm生态多层板柜体+PET肤感平开门+18mm厚背板", "万华禾香ENF板/鲁丽欧松板柜体+22mm加厚混油/烟熏木皮门板+PUR激光封边", "奥地利爱格F4星柜体+70丝北美胡桃真木皮/意大利ICA开放漆门板+全隐形连接件")),
    ("mw_base_bookcase_curio", "millwork", "定制柜投影基价", "多宝格展示书柜/餐边柜[双色混搭柜体+层板]", "㎡", (85, 0, 895), (125, 0, 1455), (190, 0, 2290),
     ("ENF级18mm双饰面多层板双色套格+25mm加厚承重层板", "爱格/千年舟ENF多层板+胡桃木皮与哑光烤漆双色多宝格+36mm加厚抗弯层板", "FAS级黑胡桃天然木皮六面无缝包覆多宝格+蜂窝铝内芯防变形厚层板")),
    ("mw_base_kitchen_lower", "millwork", "定制柜投影基价", "中西厨多层防潮地柜投影基价[台面石材单列]", "㎡", (90, 0, 960), (130, 0, 1450), (190, 0, 2290),
     ("ENF级18mm防潮多层板柜体+水槽位整张铝箔防潮底板+双饰面门板", "露水河/兔宝宝ENF海洋防潮多层板+22mm肤感烤漆免拉手J型槽门板+铝合金踢脚线", "进口克诺斯邦防潮板+意大利Fenix纳米热修复门板+全铝合金水槽防水舱柜体")),
    ("mw_base_wall_upper", "millwork", "定制柜投影基价", "中西厨吊柜/书房薄吊柜投影基价[进深300~380mm]", "㎡", (75, 0, 745), (105, 0, 1175), (160, 0, 1820),
     ("ENF级18mm多层板薄吊柜+隐形重型吊码固定+底板下挂免拉手", "爱格/兔宝宝ENF柜体+混油烤漆/木皮同色底板一体化吊柜+海蒂诗重型防脱吊码", "进口爱格柜体+真木皮烤漆六面同色薄吊柜+意大利Camar承重隐形吊码")),
    ("mw_base_tatami_platform", "millwork", "定制柜投影基价", "榻榻米高箱储物地台床水平投影基价[含上翻透气盖板]", "㎡", (85, 0, 895), (120, 0, 1360), (180, 0, 2100),
     ("ENF级18mm实木多层板井字格承重箱体+透气孔上翻气压支撑盖板", "兔宝宝ENF级25mm加厚承重龙骨箱体+底部防潮垫层+液压缓冲静音上翻门+外侧抽屉口", "进口芬兰松实木指接芯防潮箱体+黄铜透气暗扣+重型静音气撑及木皮收边踏步")),
    ("mw_base_study_desk", "millwork", "定制柜投影基价", "定制连体加厚书桌/梳妆台按延米基价", "m", (80, 0, 780), (110, 0, 1170), (160, 0, 1820),
     ("36mm加厚ENF实木多层台面+隐藏式穿线盒+墙面重型三角暗支架", "50mm加厚内部穿方钢防垂悬挑桌面+胡桃木皮倒圆角+抽屉格栅前脸", "60mm内嵌槽钢悬挑原木厚皮桌面+翻盖刷毛黄铜线盒+绒布首饰分格内衬")),
    ("mw_base_vanity_cabinet", "millwork", "定制柜投影基价", "卫浴防潮悬空浴室柜体按延米基价[台面单列]", "m", (95, 0, 885), (130, 0, 1350), (190, 0, 2190),
     ("18mm海洋防潮多层板悬空柜体+U型避让下水抽屉+防潮封边", "橡木实木多层海洋板+聚氨酯防水封闭底漆+混油/胡桃木皮防潮烤漆悬空柜", "进口缅甸柚木/红橡实木防潮柜体+游艇级双组份防水漆+重型穿墙悬挑钢架")),
    ("mw_base_mirror_cabinet", "millwork", "定制柜投影基价", "卫浴超薄防雾多门美妆智能镜柜立面投影基价", "㎡", (85, 0, 795), (115, 0, 1165), (170, 0, 1810),
     ("150mm超薄防潮铝木柜体+5mm无铜高清银镜门+基础除雾膜", "阳极氧化铝超薄内胆+双面无铜高清防爆银镜+一键电热除雾+侧边柔光美妆灯", "极窄黄铜包边嵌入式智能镜柜+双面镜门+恒温除雾+柜内吹风机充电插座舱")),
    ("mw_add_fluted_door", "millwork", "定制工艺增项", "CNC半圆弧木格栅造型门板升级增项", "㎡", (0, 0, 220), (0, 0, 380), (0, 0, 680),
     ("高密基材CNC铣半圆槽覆PVC同色膜门板工艺差价", "22mm欧松基材贴60丝天然胡桃木皮CNC精铣半圆格栅哑光清漆门板增项", "25mm北美黑胡桃实木拼板精铣立体半圆格栅+手工打磨木蜡油开放漆增项")),
    ("mw_add_roman_pilaster", "millwork", "定制工艺增项", "2.48m通顶外包半圆罗马立柱及圆弧护板增项", "根", (20, 0, 220), (30, 0, 330), (50, 0, 580),
     ("定型多层弯曲板包覆科技木皮通顶半圆装饰立柱", "实木铣槽罗马柱芯贴天然烟熏胡桃木皮2.48m通顶无缝拼接圆弧立柱", "FAS级北美黑胡桃整木车制通顶立体凹槽古典罗马立柱及上下黄铜柱础套圈")),
    ("mw_add_pearl_back", "millwork", "定制奢材增项", "天然珍珠贝母马赛克手工拼贴展示背板增项", "㎡", (40, 0, 480), (60, 0, 920), (90, 0, 1590),
     ("珠光质感贝壳纹艺术饰面板9mm定制背板升级", "天然淡水珍珠贝母密拼马赛克9mm防潮基板手工镶嵌展示背板", "深海白蝶贝原贝极窄无缝手工拉丝拼花背板+表面高透纳米抗黄变封釉")),
    ("mw_add_luxury_stone_top", "millwork", "定制奢石增项", "橱柜/水吧/浴室柜天然冷翡翠奢石台面及防溅背板[含台下盆精磨开孔]", "m", (60, 20, 700), (110, 40, 2130), (160, 60, 3580),
     ("20mm厚中旗/赛凯隆食品级双色石英石台面+一体挡水条+台下盆加固开孔", "20mm厚天然冷翡翠大理石/进口德赛斯岩板台面+高防溅背板+纳米防渗晶面处理", "30mm法式厚边整板巴西天然冷翡翠奢石连纹台面与通高防溅背板+食用级纳米盾封釉")),
    ("mw_add_glass_brass_shelf", "millwork", "定制五金灯光增项", "12mm超白钢化玻璃层板+双道拉丝黄铜护栏增项", "m", (20, 0, 240), (30, 0, 390), (45, 0, 635),
     ("10mm钢化超白玻璃活动层板+铝合金香槟金前挡杆", "12mm晶莹超白钢化磨斜边玻璃层板+定制实心H62拉丝黄铜双道防滑护栏", "12mm超白低铁双面增透钢化玻璃+手工纯铜拉丝抗氧化双层古典酒架护栏")),
    ("mw_add_led_shelf_strip", "millwork", "定制五金灯光增项", "柜内铣槽嵌入式3000K防眩LED灯带含铝槽24V变压器及感应开关", "m", (15, 0, 65), (20, 0, 95), (30, 0, 155),
     ("板材底铣槽卡入黑钛铝型材+24V高显指3000K灯带+门磁感应", "45°斜照防眩极窄铣槽铝型材+Ra≥95无光斑硅胶灯带+隐藏式变压器检修仓+手扫/门控", "捷德韦尔/海蒂诗原装极窄免铣超薄嵌入式智能软启动灯带系统含分路驱动")),
    ("mw_add_blum_drawer", "millwork", "定制五金灯光增项", "百隆/海蒂诗阻尼托底轨抽屉/拉篮五金组件增项", "只", (20, 0, 160), (25, 0, 295), (35, 0, 545),
     ("东泰DTC/悍高三节全拉出静音阻尼托底隐藏轨木抽", "奥地利百隆Blum Tandem托底阻尼隐藏滑轨+16mm实木多层拼框抽屉", "奥地利百隆Blum Legrabox乐薄金属骑马抽/海蒂诗InnoTech阻尼高帮抽组件")),
    ("mw_add_hinge_pull_upgrade", "millwork", "定制五金灯光增项", "进口阻尼缓冲铰链及极简拉丝黄铜拉手升级包[按门扇核计]", "扇", (5, 0, 35), (8, 0, 68), (12, 0, 138),
     ("悍高/DTC二段力液压缓冲快装铰链2~3只+锌合金极简拉手", "奥地利百隆Blum快装一体阻尼铰链(每扇3~4只)+实心H59拉丝黄铜定制拉手", "百隆黑曜石暗藏阻尼铰链/萨郦奇Salice天地轴铰链+进口手工锻造纯铜拉手")),
    ("mw_add_upholstered_pad", "millwork", "定制软包增项", "榻榻米头墙真皮竖分格软包靠背/飘窗羊羔绒软包坐垫定制", "㎡", (40, 0, 380), (55, 0, 625), (80, 0, 1080),
     ("9mm底板+35D高回弹海绵+超纤皮/棉麻防污面料硬包软垫", "阻燃欧松底板+45D高密慢回弹海绵+纳帕超纤皮竖分格床头软包/重磅羊羔绒飘窗垫", "进口头层小牛皮手工车线竖格靠背软包+50D乳胶复合羽绒飘窗坐垫含隐形防滑底扣")),
)


def _row_to_entry(row: RawRateRow) -> RateEntry:
    key, pillar, cat, title, unit, std, prem, lux, notes = row
    return RateEntry(
        rate_key=key,
        pillar=pillar,
        category=cat,
        title=title,
        unit=unit,
        tiers={
            "standard": TierPriceTriplet(labor=std[0], aux=std[1], main=std[2]),
            "premium": TierPriceTriplet(labor=prem[0], aux=prem[1], main=prem[2]),
            "luxury": TierPriceTriplet(labor=lux[0], aux=lux[1], main=lux[2]),
        },
        spec_notes={"standard": notes[0], "premium": notes[1], "luxury": notes[2]},
    )


def _coerce_triplet(base: TierPriceTriplet, patch: object, ctx: str) -> TierPriceTriplet:
    if isinstance(patch, (list, tuple)) and len(patch) == 3:
        return TierPriceTriplet(labor=float(patch[0]), aux=float(patch[1]), main=float(patch[2]))
    if isinstance(patch, dict):
        merged = {**base.model_dump(), **patch}
        return TierPriceTriplet.model_validate(merged)
    raise ValueError(f"{ctx}: expected dict or [labor, aux, main] triplet, got {type(patch).__name__}")


def load_shanghai_rate_card(custom_json: Path | None = None) -> dict[str, RateEntry]:
    """Load Shanghai 2026 3-tier rate card (51 canonical keys) with optional JSON overrides."""
    card: dict[str, RateEntry] = {row[0]: _row_to_entry(row) for row in _SH_2026_ROWS}
    if custom_json is None:
        return card
    if not custom_json.exists():
        raise FileNotFoundError(f"Custom rate card JSON not found: {custom_json}")
    try:
        payload = json.loads(custom_json.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in custom rate card '{custom_json}': {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"{custom_json}: root must be a JSON object mapping rate_key -> override")

    raw_rates = payload.get("rates") if isinstance(payload.get("rates"), dict) else payload
    assert isinstance(raw_rates, dict)
    valid_tiers: set[QuoteTier] = {"standard", "premium", "luxury"}

    for key, patch in raw_rates.items():
        if key not in card:
            raise ValueError(f"{custom_json}: unknown rate_key '{key}'")
        if not isinstance(patch, dict):
            raise ValueError(f"{custom_json}:{key}: override must be a JSON object")
        cur = card[key]
        data = cur.model_dump()
        for scalar in ("pillar", "category", "title", "unit"):
            if scalar in patch:
                data[scalar] = patch[scalar]
        if "tiers" in patch:
            if not isinstance(patch["tiers"], dict):
                raise ValueError(f"{custom_json}:{key}.tiers: must be a dict of tier overrides")
            for t_name, t_val in patch["tiers"].items():
                if t_name not in valid_tiers:
                    raise ValueError(f"{custom_json}:{key}.tiers: invalid tier '{t_name}'")
                data["tiers"][t_name] = _coerce_triplet(
                    cur.tiers[t_name], t_val, f"{custom_json}:{key}.tiers.{t_name}"
                ).model_dump()
        if "spec_notes" in patch:
            if not isinstance(patch["spec_notes"], dict):
                raise ValueError(f"{custom_json}:{key}.spec_notes: must be a dict")
            data["spec_notes"] = {**cur.spec_notes, **patch["spec_notes"]}
        card[key] = RateEntry.model_validate(data)
    return card
