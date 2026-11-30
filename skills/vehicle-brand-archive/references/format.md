# 车辆品牌档案格式

每份归档使用独立目录。原始清单使用 UTF-8，JSONL 每个非空行是一项独立证据，物理行号从 1 开始。字段名区分大小写。未知字段会保留在原始对象、离线目录以及 SQLite 和 CSV 的 raw_json 列中。

## 输入清单

| 文件 | 必填内容 | 可选内容 |
| --- | --- | --- |
| archive.json | 一个含 brand、date、scope 的对象，三者均为非空字符串 | 标注日期口径、市场边界、作者等额外字段 |
| records.jsonl | 每条含唯一 id、kind、原始 name 和 source_url，至少一条 | publisher、market、period、family、generation、chassis、aliases、description、dimensions、field_sources 和其他原始字段 |
| assets.jsonl | 每条含唯一 id、kind、status、source_url | title、original_url、credit、rights、width_px、height_px 及额外字段。saved 还须提供 path 和 sha256 |
| links.jsonl | 每条含已存在的 record_id、asset_id 和 scope，三项组合唯一 | note，可说明手册覆盖多个年款或某图归属整代车系 |
| coverage.jsonl | 每条含 scope、source_url 和 status | note、市场、检索范围、已检查页数、平台不可见原因等额外字段 |

archive.json 和 records.jsonl 为必需输入，其余三个 JSONL 文件可以为空或省略。URL 使用绝对 HTTP 或 HTTPS 地址。给型号观察、地区款、概念车等使用有意义的 kind，分类按证据性质决定。政府登记记录使用 registration，社交平台作品使用 social。来自官网、俱乐部和报刊的同一型号可以保留多条独立证据，每条各用稳定的字符串 id。

aliases 接受非空字符串数组。field_sources 是开放的对象，可按字段保留来源 URL、页码、表名、采集日期或不同来源的冲突值。空缺的可选字段可以省略或置为 null。保存来源原文时保留市场、年代、大小写和单位。

### 尺寸

dimensions 的每个键代表一种明确的测量口径，例如 length、width、width_with_mirrors、height、wheelbase。可分别使用 width_without_mirrors、height_with_roof_rails 等更精确的键。每个值必须是含非空 raw 字符串的对象。

```json
{
  "length": {"raw": "3,800–3,845 mm", "locator": "Table 4, p. 18"},
  "wheelbase": {"raw": "2,485 mm", "mm": 2485, "source_url": "https://example.org/manual.pdf#page=21", "locator": "Printed page 18"},
  "width_with_mirrors": {"raw": "77.1 in", "mm": 1958.34}
}
```

只有原文支持单个明确的值时才填写数值 mm。范围、多个版本和口径不明的数字保留 raw。英寸换算使用 25.4 毫米／英寸，原始单位留在 raw。每项可单独记录 source_url 和 locator。导出的维度行优先使用该项 source_url，缺省时采用整条记录的原始网址。车主手册可用 PDF 物理页链接，加 locator 说明印刷页、表头、版本或选装件。已保存的 PDF 如与车型存在关联，尺寸对象可同时提供 asset_id 和 pdf_page，让读者直接打开该数值所在的本地物理页。也可把已关联 PDF 的直接网址和 #page=N 写在尺寸的 source_url。

### 素材与覆盖

- 素材 kind 支持 image、pdf、text、document、snapshot。status 支持 saved、link_only、unavailable。source_url 指向能说明来源的页面，original_url 可另存直接文件 URL。
- saved 需指向归档目录内已存在的文件。path 使用正斜杠分隔的相对路径。sha256 为该文件的完整 SHA-256 十六进制摘要。width_px 和 height_px 如提供，需为正整数。credit 写来源所给的作者或供图机构，rights 可保存授权条款和链接。多条素材可以引用同一本地文件。
- 来源把素材直接归于某一车型或年款时，links.scope 使用 exact。来源仅能证明所属车系时使用 family。只确定素材出现于同一来源页面时使用 source。每一个关联均可保留自己的 note。本地 PDF 可加整数 pdf_page（从 1 开始的 PDF 物理页），阅读器据此提供直达本地页码的链接；印刷页及多页范围可列在 note 中。
- coverage.status 可取 complete、partial、unavailable、lead。scope 写清所核查的站点、市场、时间或枚举范围。complete 仅描述该行的范围。真实但尚未核实到车型的链接，可作为 lead 保存。

## 构建与导出

从技能目录运行下列命令。ARCHIVE 指含源清单的归档目录。

```sh
python3 scripts/build_archive.py ARCHIVE
```

生成的 index.html 可以直接用浏览器打开。其外部脚本 data/catalog.js 设定 window.VEHICLE_ARCHIVE，包含 meta、records、assets、links、coverage、summary。前五项为来自原清单的完整对象或数组。阅读器不需要网络服务。data/summary.json 保存相同的计数。

| data/ 下的表 | 连接键与内容 |
| --- | --- |
| records.csv | id、kind、名称、来源、出版者、市场、年代、家族、代际、底盘、说明、别名和字段级来源 |
| names.csv | record_id、name_type、name、source_url。每个观察的主名标为 primary，别名标为 alias。同一观察内相同字符串保留一次 |
| dimensions.csv | record_id、dimension、raw、mm、source_url、locator、raw_json |
| assets.csv | id、kind、status、path、sha256、title、来源页和直接地址、署名、许可、像素、raw_json |
| links.csv | record_id、asset_id、scope、note、raw_json |
| coverage.csv | scope、source_url、status、note、raw_json |
| archive.sqlite | 包含上述六张同名表及 meta、summary 两张键值表。常用名称、分类、市场、来源、尺寸和关联字段设有索引 |

所有 CSV 采用带 BOM 的 UTF-8，双引号和换行按标准 CSV 引用。为避免表格软件执行来源里的文本公式，可能被识别为公式的文字单元格在 CSV 显示时加前置单引号。SQLite、原始 JSON 和浏览器对象继续保留原文。每张 CSV 和对应数据库表都带 manifest 和 source_line，可据此定位回输入的 JSONL 行。names 和 dimensions 的源行均在 records.jsonl。记录级额外字段保存在 raw_json，尺寸表的 raw_json 另存该尺寸对象。

summary.records 统计全部来源记录。model_observations 排除 registration 和 social，两者分别计入 registrations 和 social。names.csv 限于车型观察。distinct_names 对主名与别名的精确字符串去重，distinct_primary_names 仅对主名去重。它们均保留来源对同一车款的不同拼写。assets、saved_assets、links、coverage、dimensions 分别统计素材行、本地素材行、关联行、覆盖记录和尺寸项。by_record_kind、by_asset_kind、by_asset_status、by_coverage_status 保存分类计数。

构建时会检查唯一键、关联、路径、文件哈希与 SQLite 完整性。输出先在同一文件系统内暂存，校验后逐文件原子替换。data/.vehicle-archive-build.json 记录生成文件的哈希，data/.vehicle-archive.lock 用于并发构建互斥。重复构建会保留无关文件和已编辑的输出，遇到内容冲突会报告具体路径。先将该文件另存，再重跑命令即可更新。发生中断后可用相同命令重试。
