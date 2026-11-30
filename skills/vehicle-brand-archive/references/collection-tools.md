# 批量保存工具

命令中的脚本路径相对于本技能目录。使用 Python 3.9 或更新版本。保存图片使用 Pillow。每次完整采集的品牌、市场、官网、历史目录与独立来源由执行者确认。以下工具分别负责已确定的资源、以及 Commons 分类的候选图片。

## 资源队列

在采集工作目录写单独的 JSONL 队列，例如 `press-queue.jsonl`，每行一个对象。必填 `id`、`kind`、`source_url`。给出 `original_url` 可保存原件，`download_url` 可指定实际下载的公开预览或派生文件。没有这两项时仅保存来源页线索。提供可得的 `title`、`credit`、`rights`、`license_url` 和图版/图注。相同内容来自多个来源时各设证据 ID。来源网页如需离线保存可用 kind=snapshot，另存结构化的正文摘录或文本。档案只记录明确的原文摘录、事实或已有文字。图片中手工估算的尺寸不能写入车型规格。

```bash
python3 scripts/collect_assets.py /path/to/brand-archive /path/to/press-queue.jsonl
```

文件按内容散列落在 media、documents、texts 或 raw，下载状态写入根目录 assets.jsonl。多份队列可依次并入同一档案。重跑会复核已有文件的散列并复用成功项。若来源换版或希望同时保存缩略图与大图，分配新 ID 并在元数据里说明版本。已保存的字节数和像素来自本地文件。运行返回 2 表示有资源仍未取得，详情见 download_error；刊登页可读但源文件不可得时保留其来源和状态。根据来源要求，可用环境变量 VEHICLE_ARCHIVE_USER_AGENT 设置含运营方真实联系信息的标识。文件更新按批原子替换，执行者并行研究时分别写队列，由一个写入者合并。

## Wikimedia Commons 图片发现

先浏览品牌、车型及代际的实际分类页，确认分类边界。输入真实分类名称（可重复使用 --category）。下例演示一个分类的抽查。

```bash
python3 scripts/commons_queue.py /path/to/commons-queue.jsonl --category 'Mini Cooper S (R53)' --limit 3
```

去掉 --limit 将枚举分类内所有直接文件。确认车型相关的子分类后可逐项补跑。脚本以 Commons 文件 page ID 合并多分类出处，同时保留文件页、原件地址、发布者预览、元数据、署名、许可和上游链接。--width 控制首选预览宽度，0 选择原图；输出记录实际请求的版本。未核明的作者或许可保持空值，并可从文件页补证。分类包含细节、概念车、改装或模型，执行者应审核范围后，将选中的队列交给 collect_assets.py，并按适用范围写入 links.jsonl。已收集多种来源时，可按实际需要并入整个合格队列。

相邻的 `commons-queue.jsonl.coverage.jsonl` 逐分类记录原站总数、枚举数、合格栅格候选数、取样上限或不可访问原因。将对应行合并到档案的 coverage.jsonl，另记已入选、已下载和校验后的数字。来源变动会导致计数暂时不一致，官网库、地方目录、政府表也应分别按各自口径核对。

## 正文与政府资料

原始站点可能同时提供 HTML、结构化数据、图册 PDF 和媒体原件。保存最能支持具体事实的载体，并给 TXT 摘录或 OCR 转录写明上游 URL、物理页、印刷页或表格位置。文本提取自 PDF 时，给车款同时关联 PDF 与文本。能耗、型式认证、累计上牌量和品牌车型表分别保留来源定义、日期、地域及重叠范围；大数据可另存全量品牌子集，再把每条记录的原始主键和下载页写入索引。对只报合计或无原件的社交引用，使用记录或 link_only 条目即可。

## 美国 FuelEconomy.gov 车型配置

下列命令从官方 Find a Car 总表列出指定品牌在该美国数据快照中的全部配置。按原表 make 列的完整拼写匹配，区分大小写，可重复传入 --make。使用独立输出目录，避免与主档案或其他来源同名。官方页面列有数据范围和字段含义。[下载页](https://www.fueleconomy.gov/feg/download.shtml) · [数据字典](https://www.fueleconomy.gov/feg/ws/index.shtml)

```bash
python3 scripts/epa_configurations.py /path/to/us-epa-subset --make Polestar --make Rivian --download
python3 scripts/epa_configurations.py /path/to/us-epa-subset --make Polestar --make Rivian --input /path/to/vehicles.csv.zip
```

本地输入也可使用解压后的 vehicles.csv。records.jsonl 按官方车辆 ID 去重，每行是一项美国能耗评级配置。name 与 make 保留来源拼写，model_year 是美国年款，source_url 打开对应车辆的官方详情页。raw_fields 保留每个原始列值，source_row_number 和 source_end_line 是 CSV 物理行号，source_data_record 从第一条数据行计数。完全相同的重复记录列在 duplicate_source_rows，下游合并可按稳定 id 去重。

coverage.jsonl 对每个品牌记录扫描量、匹配行、独立配置和适用年款。匹配数为零只说明该快照中没有该拼写的记录。source.json 保存下载地址、处理时间、字段顺序及输入与 CSV 的 SHA-256。原始输入按内容哈希存入 raw/，更新时保留先前快照的字节。筛选结果可按 id 并入主档案 records.jsonl，再合并覆盖记录。若移动原件，请同步更新绑定到子目录的 source_file 相对路径。重复运行会更新工具之前生成且未经修改的三个结果文件。把不同筛选范围长期并列保留时，分别使用输出目录。
