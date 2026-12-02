# 研究底稿与报告构建

先按[设计研究方法](design-study.md)完成资料审阅、分型和照片标注。在档案的独立研究工作目录保存 UTF-8 的 research.json，便于根据新证据更新。构建器由执行者运行。原建档脚本仍按原方式独立使用。

## 输入

标准档案直接读取 archive.json、records.jsonl、assets.jsonl 和 links.jsonl。使用档案实际 ID，不以展示名称连接。research.json 的顶层字段如下，各复数字段为数组。

| 字段 | 每项内容 |
| --- | --- |
| brand_dna | 对象含 keywords（3～4 个不同中文形容词）、conclusion（用具体部件解释关键词与跨代结论）、evidence_ids（原始记录 ID 数组）。 |
| styles | 每项含唯一 id、name、keywords（3～4 个中文形容词）、description（词与实物特征的对应）、colour_logic（主副色落点）、boundary（易混分支、反例或适用边界）、evidence_ids。 |
| assignments | 每条来源记录恰好一项，含 record_id、style_ids、reason。允许多个主题。证据不足、登记或社交线索未能支持风格时，保留原身份，填空数组并在 reason 写明原因。 |
| samples | 每张实车照片含唯一 id、style_id（本图用于面积汇总的主题）、record_id、asset_id、view（方向及篷顶状态等）、observation、grid、colours。record_id 已归入该风格。 |
| comparisons | 每项含 title、observation、evidence_ids。将关键年代演变、同口径尺寸比较、例外，以及必要的色单去重敏感性结论写入此处。 |
| statistics | 每项含 kind（availability、allocation 或 sales）、label、整数 numerator 和 denominator、unit（配置、色单、辆等）、scope（列明地区、时期、字段、去重及缺失口径）、evidence_ids。照片面积由 samples 自动计算。 |
| limits | 字符串数组。逐项说明缺少照片或色单的风格／市场、图像视角和任何影响结论的资料缺口。 |

每个结论的 evidence_ids 应能定位到实际资料。批量统计可引用代表原始行及完整枚举来源，并保留重算查询或筛选规则。统计字段的分母须大于零；没有该类证据时填空数组，不填零或虚构统计。只有完全缺少可归纳的风格与品牌造型证据时，才可令 styles、brand_dna.keywords 和相应证据数组为空，并在 conclusion、limits 解释止于哪一步。

**实测标注片段。** 下例只演示编码和舍入，实际研究按照片分辨率和细节选用较密网格。

~~~json
{
  "id": "rear-quarter-01",
  "style_id": "urban",
  "record_id": "model-01",
  "asset_id": "photo-01",
  "view": "左后侧，硬顶闭合",
  "observation": "车门和后翼子板连成主色面，顶盖形成对比。",
  "grid": [".BB.", "A.AA", ".AA."],
  "colours": [
    {"code": "A", "name": "车门与翼子板的蓝色", "hex": "#507798"},
    {"code": "B", "name": "顶盖白色", "hex": "#E5E3D9"}
  ]
}
~~~

grid 每行等长，按校正 EXIF 方向后的**完整照片**进行等分；从左至右、从上至下记录格心。点号代表排除，其余为 A～Z 单字符。每个实际出现的标记对应一个颜色条目。上例共 7 个有效点，A 占 5/7，B 占 2/7。构建器从点数重算百分比，用最大余数法分配到 0.1 个百分点，使单图合计 100%。原图复核 SHA-256，同一照片选择一个主要测量风格。

素材应为 saved 状态的真实 image。对 exact 车型关联，直接沿用记录。family 关联另填 identity_note 说明为何可用于该车系、图中哪些配置不能确认。仅有 source 关联或额外出处独立识别车辆时，同时填写 identity_note、identity_source_url，写出完整证据链。作者与许可来自素材记录；原站未列时如实保留。

## 生成与复核

从技能目录执行。使用能导入 Pillow 的 Python 与可加载 @oai/artifact-tool 的 Node.js。Codex Desktop 可先用工作区依赖工具取得成套 Python 和 Node，再用返回的 Python 执行。构建器会识别同一依赖包内的 Node，也支持 --node、NODE_PATH 或 VEHICLE_ARTIFACT_MODULE（指向模块入口文件）。已有其他运行环境时按实际安装位置调用。

~~~sh
python3 scripts/build_design_report.py /path/to/brand-archive /path/to/work/research.json
~~~

默认生成“设计DNA研究/品牌名设计DNA与历史配色.html”和同名 .pptx。两份文件共用同一研究数据，均成功后一起发布。已有同名目录时写入带时间的同级版本。可用 --output-dir 指定独立目录。HTML 内嵌实测照片、来源索引及原始记录字段，PPTX 内嵌所用照片，均可移走阅读。

**旧档案。** 先查看实际表结构。原 Mini 旧版的 models、media、model_media 及可选的 family_media 表可以直接只读分析。research.json 另提供 archive_meta 对象，填写从原档核实的 brand、date、scope，运行时加 --legacy-db data/mini.sqlite。该模式的逐条映射覆盖 models；另表登记、文档和来源的规模与用途在范围或限制中说明。其他旧格式可在独立工作目录将资料按[现有清单格式](format.md)映射，沿用原 ID，用副本或硬链接引用实物；无需改写原档。

构建器能校验 ID、关键词数量、样本关联、原图散列、网格、分子分母和 PPTX 包。最终仍需用照片和资料核对形容词是否成立，并用浏览器与演示软件检查所交付的版面。
