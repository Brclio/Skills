#!/usr/bin/env node
/** Render a normalized vehicle-brand design study as an editable PowerPoint. */
import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';

const WIDTH = 1280;
const HEIGHT = 720;
const FONT = process.env.VEHICLE_PPTX_FONT || 'Hiragino Sans GB';
const COLOR = {ink:'#162720', green:'#154638', pale:'#F5F5EF', muted:'#51615A', accent:'#C9E39D'};
const MARGIN = 62;
const INNER = WIDTH - 2 * MARGIN;

async function loadArtifactTool() {
  const entry = process.env.VEHICLE_ARTIFACT_MODULE;
  if (entry) return import(entry.startsWith('file:') ? entry : pathToFileURL(path.resolve(entry)).href);
  const packageName = '@oai/artifact-tool';
  let firstError;
  try { return await import(packageName); } catch (error) { firstError = error; }
  const require = createRequire(import.meta.url);
  // CommonJS resolution honors NODE_PATH; also accept an installation in the caller's project.
  const roots = [process.cwd(), ...(process.env.NODE_PATH || '').split(path.delimiter).filter(Boolean)];
  try { return await import(pathToFileURL(require.resolve(packageName, {paths:roots})).href); }
  catch (error) {
    throw new Error('无法加载 @oai/artifact-tool。可设置 VEHICLE_ARTIFACT_MODULE 指向已安装模块的入口。', {cause:firstError || error});
  }
}

// Keep ordinary Latin model names whole. Split oversized identifiers at grapheme boundaries.
const graphemes = new Intl.Segmenter(undefined,{granularity:'grapheme'});
function unitCost(segment) {
  if (/[^\x00-\x7f]/u.test(segment)) return 1.02;
  if (/[MW@%#&]/.test(segment)) return .95;
  return /[A-Z0-9]/.test(segment) ? .73 : .62;
}
function wrapLines(value, width, fontSize, bold=false) {
  const capacity = width / fontSize / (bold ? 1.13 : 1.09);
  const lines = [];
  for (const block of String(value ?? '').replaceAll('\r','').split('\n')) {
    let line = '', units = 0;
    function append(text,cost) {
      if (line && units+cost>capacity) {lines.push(line.trimEnd());line='';units=0;}
      if (line || text.trim()) {line+=text;units+=cost;}
    }
    const tokens=block.match(/[A-Za-z0-9]+(?:[._/'’-][A-Za-z0-9]+)*|[^A-Za-z0-9]+/gu)||[];
    for(const token of tokens) {
      const segments=Array.from(graphemes.segment(token),g=>g.segment);
      const total=segments.reduce((sum,g)=>sum+unitCost(g),0);
      if(/^[A-Za-z0-9]/.test(token) && total<=capacity)append(token,total);
      else for(const segment of segments)append(segment,unitCost(segment));
    }
    if (line || !block) lines.push(line.trimEnd());
  }
  return lines;
}
function number(n) { return Number(n).toLocaleString('en-US'); }
function percent(n) { return Number(n).toLocaleString('en-US',{minimumFractionDigits:0,maximumFractionDigits:2})+'%'; }
function addText(s,text,x,y,width,size,opts={}) {
  if (!text) return;
  const shape=s.shapes.add({name:opts.name||String(text).slice(0,60),geometry:'textbox',
    position:{left:x,top:y,width,height:opts.height||Math.ceil(size*1.46)},
    fill:'none',line:{fill:'none',width:0}});
  shape.text=String(text);
  shape.text.style={typeface:FONT,fontSize:size,bold:!!opts.bold,color:opts.color||COLOR.ink,
    verticalAlignment:'middle',alignment:opts.align||'left',wrap:'none',autoFit:'none',insets:0};
}
function boundedHeading(s,text,x,y,width,maxSize,minSize=21,maxLines=2) {
  let size=maxSize,lines;
  while (true) {
    lines=wrapLines(text,width,size,true);
    if(lines.length<=maxLines || size<=minSize)break;
    size-=1;
  }
  const visible=lines.slice(0,maxLines);
  // Unusually long names are printed in full in the slide notes or body.
  if(lines.length>maxLines) visible[maxLines-1]=Array.from(visible[maxLines-1]).slice(0,-2).join('')+'…';
  visible.forEach((line,i)=>addText(s,line,x,y+i*size*1.28,width,size,{bold:true}));
  return visible.length*size*1.28;
}
function sampleBytes(photo) {
  const match=String(photo||'').match(/^data:image\/(jpeg|jpg|png);base64,([\s\S]+)$/i);
  if(!match)throw new Error('样本图片需要可解码的 JPEG 或 PNG data URL。');
  const bytes=Buffer.from(match[2],'base64');
  if(!bytes.length)throw new Error('样本图片无数据。');
  return {blob:bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),contentType:match[1].toLowerCase()==='png'?'image/png':'image/jpeg'};
}

function makeDeck(Presentation,data) {
  const deck=Presentation.create({slideSize:{width:WIDTH,height:HEIGHT}});
  const records=new Map(data.records.map(r=>[r.id,r]));
  const groups=new Map(data.styles.map(s=>[s.id,s]));
  const photosByGroup=new Map();
  for(const sample of data.samples) {
    if(!photosByGroup.has(sample.style_id))photosByGroup.set(sample.style_id,[]);
    photosByGroup.get(sample.style_id).push(sample);
  }
  const filesByStyle=new Map(data.styles.map(x=>[x.id,0]));
  let classified=0,overlap=0;
  for(const record of data.records) {
    const assigned=new Set(record.style_ids||[]);
    if(assigned.size)classified++;
    if(assigned.size>1)overlap++;
    for(const id of assigned)filesByStyle.set(id,(filesByStyle.get(id)||0)+1);
  }
  function notes(ids=[],raw=[],sample) {
    const parts=raw.filter(Boolean);
    for(const id of new Set(ids||[])) {
      const r=records.get(id);
      parts.push(r ? [r.id,r.name,r.period,r.market,r.chassis,r.source_url].filter(Boolean).join(' · ') : String(id));
    }
    if(sample)parts.push(['图片',sample.id,sample.asset_id,sample.source_url,sample.credit,sample.rights,sample.license_url,sample.identity_note,sample.identity_source_url].filter(Boolean).join('\n'));
    return parts.join('\n\n');
  }
  function open(section,title,info='') {
    const s=deck.slides.add();
    s.background.fill=COLOR.pale;
    boundedHeading(s,section,MARGIN,29,INNER,17,13,1);
    boundedHeading(s,title,MARGIN,68,INNER,43,24,2);
    addText(s,String(deck.slides.items.length).padStart(2,'0'),1134,660,84,15,{align:'right',color:COLOR.muted});
    s.speakerNotes.text=info;
    return s;
  }
  function evidenceLabels(ids) {
    return (ids||[]).slice(0,3).map(id=>{const r=records.get(id);return r ? [r.name,r.period].filter(Boolean).join('，')+'（'+id+'）' : id;}).join('；');
  }
  function prose(section,title,blocks,info) {
    let s,top,pageNo=0;
    function next(){pageNo++;s=open(section,pageNo>1?title+'（续）':title,info);top=184;}
    next();
    for(const [label,value] of blocks) {
      if(!value)continue;
      const lines=wrapLines(value,INNER,26);
      for(let i=0;i<lines.length;) {
        const labelSpace=label?46:0;
        if(top+labelSpace+39>640)next();
        if(label){addText(s,label+(i?'（续）':''),MARGIN,top,INNER,21,{bold:true,color:COLOR.green});top+=labelSpace;}
        const take=Math.max(1,Math.min(lines.length-i,Math.floor((640-top)/38)));
        for(const line of lines.slice(i,i+take)){addText(s,line,MARGIN,top,INNER,26);top+=38;}
        i+=take;
        if(i<lines.length)next();
      }
      top+=24;
    }
  }
  const scopeNotes=notes([], [data.brand,data.date,data.scope]);
  {
    const s=deck.slides.add();s.background.fill=COLOR.green;
    addText(s,'车型设计研究',MARGIN,55,INNER,27,{color:COLOR.accent,bold:true});
    const nameLines=wrapLines(data.brand,INNER,62,true);
    nameLines.slice(0,2).forEach((l,i)=>addText(s,l,MARGIN,140+80*i,INNER,62,{bold:true,color:'#FFFFFF'}));
    addText(s,'设计 DNA 与历史配色',MARGIN,340,INNER,60,{bold:true,color:'#FFFFFF'});
    addText(s,String(data.date||''),MARGIN,597,INNER,23,{color:COLOR.accent});
    s.speakerNotes.text=scopeNotes;
  }
  const brand=data.brand_dna;
  prose('品牌设计 DNA',data.brand,[['设计形容词',brand.keywords.join('、')],['核心结论',brand.conclusion],['代表记录',evidenceLabels(brand.evidence_ids)]],
    notes(brand.evidence_ids,[data.brand,brand.conclusion,data.scope]));
  prose('档案覆盖','研究范围与计数口径',[
    ['覆盖范围',data.scope],['来源记录',`共 ${number(data.records.length)} 条。可归入至少一种风格的记录有 ${number(classified)} 条，${number(overlap)} 条跨风格，另有 ${number(data.records.length-classified)} 条待判。记录数包含同一车型的不同资料、年款及地区版本。`],
    ['照片样本',data.samples.length?`${number(data.samples.length)} 张样本图，共 ${number(data.samples.reduce((total,v)=>total+v.valid,0))} 个有效格心。每图的颜色占比以该图有效格心为分母。`:'当前资料没有可量测的样本。颜色面积留待有合适实车照片后测量。']],scopeNotes);
  const fmt=n=>Math.round(n*10)/10+'%';
  const summaries=data.styles.map(style=>{
    const samples=photosByGroup.get(style.id)||[];
    const shares=samples.filter(s=>s.valid>0 && s.colours.length).map(s=>s.colours.reduce((v,c)=>Math.max(v,c.pct),0));
    const average=shares.length?shares.reduce((a,b)=>a+b,0)/shares.length:0;
    const range=shares.reduce(([min,max],v)=>[Math.min(min,v),Math.max(max,v)],[100,0]);
    return {style,samples,shares,average,range};
  });
  if(summaries.length>1) {
    const widths=[265,410,158,INNER-833];
    const pages=[];
    let pageRows=[],used=0;
    for(const summary of summaries) {
      const {style,shares,range}=summary;
      const colours=!shares.length?'无实测样本':shares.length===1?fmt(range[0]):fmt(range[0])+' 至 '+fmt(range[1]);
      const names=wrapLines(style.name,widths[0]-32,20,true);
      const words=wrapLines(style.keywords.join('、'),widths[1]-32,20);
      const lines=Math.max(names.length,words.length,1);
      for(let i=0;i<lines;i+=5) {
        const nr=names.slice(i,i+5),kw=words.slice(i,i+5);
        const height=Math.max(49,Math.max(nr.length,kw.length)*29+18);
        if(pageRows.length && used+height>365){pages.push(pageRows);pageRows=[];used=0;}
        pageRows.push({summary,height,values:[nr.join('\n'),kw.join('\n'),i?'':number(shares.length),i?'':colours]});
        used+=height;
      }
    }
    if(pageRows.length)pages.push(pageRows);
    pages.forEach((rows,n)=>{
      const shown=[...new Set(rows.map(r=>r.summary))];
      const ids=shown.flatMap(v=>[...v.style.evidence_ids,...v.samples.map(s=>s.record_id)]);
      const sampleNotes=shown.flatMap(v=>v.samples.map(s=>notes([],[],s)));
      const title=pages.length>1?`风格与配色对照（${n+1}/${pages.length}）`:'风格与配色对照';
      const s=open('设计 DNA / 风格总览',title,notes(ids,[...shown.map(v=>v.style.name+' · '+v.style.keywords.join('、')),...sampleNotes]));
      const values=[['风格名称','设计形容词','实测照片数','每图最大色组占比'],...rows.map(r=>r.values)];
      const heights=[51,...rows.map(r=>r.height)];
      const t=s.tables.add({rows:values.length,columns:4,left:MARGIN,top:165,width:INNER,
        height:heights.reduce((a,b)=>a+b,0),columnWidths:widths,values});
      t.styleOptions={headerRow:false,bandedRows:false};t.borders.assign({style:'solid',fill:'#CCD3CD',width:1});
      for(let r=0;r<values.length;r++) {
        t.rows[r].height=heights[r];
        for(let c=0;c<4;c++) {
          const cell=t.getCell(r,c);
          cell.fill=r===0?COLOR.green:r%2?'#FFFFFF':'#EAF0E8';
          cell.text.style={typeface:FONT,fontSize:r?20:18,bold:!r||!c,color:r?COLOR.ink:'#FFFFFF',verticalAlignment:'middle'};
        }
      }
      addText(s,'每张照片取有效格心占比最大的色组。范围两端为本组样本的最低值与最高值。',MARGIN,607,INNER,20,{color:COLOR.muted});
    });
  }
  for(const {style,samples,shares,average,range} of summaries) {
    const sampleSummary=!shares.length?'现有样本不足以计算颜色面积。':
      shares.length===1?`这张照片中，占比最大的色组占 ${fmt(average)}。`:
      `${number(shares.length)} 张照片中，每图最大色组的可见面积占比为 ${fmt(range[0])} 至 ${fmt(range[1])}，按图等权平均为 ${fmt(average)}。最大色组的颜色可以随样车变化。`;
    const quantity=`归入该风格的来源记录有 ${number(filesByStyle.get(style.id)||0)} 条，实测照片 ${number(samples.length)} 张。`;
    prose('风格分类',style.name,[
      ['设计形容词',style.keywords.join('、')],['形态与部件',style.description],['颜色如何分配',style.colour_logic],['样本中的主色面积',sampleSummary],['适用边界',style.boundary],
      ['档案证据', [quantity,evidenceLabels(style.evidence_ids)].filter(Boolean).join('\n')]],
      notes([...style.evidence_ids,...samples.map(v=>v.record_id)],[style.name,style.description,style.colour_logic,style.boundary,...samples.map(v=>[v.id,v.asset_id,v.source_url,v.credit,v.rights].filter(Boolean).join(' · '))]));
  }
  for(const comparison of data.comparisons)prose('车型对照',comparison.title,[
    ['观察',comparison.observation],['代表记录',evidenceLabels(comparison.evidence_ids)]],notes(comparison.evidence_ids,[comparison.title,comparison.observation]));
  if(data.samples.length) {
    prose('颜色量测','照片上的比例怎样计算',[
      ['分母','用均匀的矩形网格覆盖整幅照片，读取每格中心的部件或颜色。分子是该颜色的有效点数，分母是这张照片所有已分类格心的数量。'],
      ['解释范围','各比例近似描述镜头中可见外表的投影面积。视角、遮挡、敞篷状态以及比格距更窄的条纹都能改变结果。色卡仅近似表达部件的底色。'],
      ['统计单位','目录出现率按符合条件的配置或条目计，公布配额按计划分配量计，有证据的销量按实际售出量计。每项统计使用各自注明的分母。']],scopeNotes);
  }
  for(const sample of data.samples) {
    const style=groups.get(sample.style_id)?.name||sample.style_id;
    const evidence=notes([sample.record_id],[style,sample.model,sample.view,sample.observation,
      `取样网格 ${sample.cols} × ${sample.rows}；${sample.valid} 个有效格心。`,
      ...sample.colours.map(c=>`${c.code} · ${c.name} · ${c.hex} · ${c.count} 点 · ${percent(c.pct)}`)],sample);
    const asset=sampleBytes(sample.image);
    const tableLeft=669,tableWidth=547,labelWidth=277;
    const colorRows=sample.colours.map(c=>({color:c,lines:wrapLines(c.name,labelWidth-26,19)}));
    const rowGroups=[];
    let page=[],height=0;
    for(const {color,lines} of colorRows) {
      for(let pos=0;pos<lines.length;pos+=4) {
        const part=lines.slice(pos,pos+4);const rowHeight=Math.max(46,part.length*26+14);
        if(height+rowHeight>310 && page.length){rowGroups.push(page);page=[];height=0;}
        page.push({color,part,rowHeight,continuation:pos>0});height+=rowHeight;
      }
    }
    if(page.length||!rowGroups.length)rowGroups.push(page);
    for(const [i,rows] of rowGroups.entries()) {
      const s=open('可见外观色面积 / '+style,sample.model+(i?'（配色续表）':''),evidence);
      s.images.add({...asset,alt:sample.model+' '+sample.view,fit:'contain',position:{left:MARGIN,top:186,width:567,height:345}});
      const caption=wrapLines([sample.asset_id,sample.view].filter(Boolean).join(' · '),566,18);
      caption.slice(0,3).forEach((line,idx)=>addText(s,line,MARGIN,544+idx*26,567,18,{color:COLOR.muted}));
      addText(s,`${sample.cols} × ${sample.rows} 网格，${number(sample.valid)} 个有效点`,tableLeft,179,tableWidth,20,{bold:true,color:COLOR.green});
      const values=[['色组','有效点数','面积占比'],...rows.map(({color,part,continuation})=>[part.join('\n'),continuation?'':String(color.count),continuation?'':percent(color.pct)])];
      const heights=[43,...rows.map(r=>r.rowHeight)];
      const t=s.tables.add({rows:values.length,columns:3,left:tableLeft,top:230,width:tableWidth,height:heights.reduce((a,b)=>a+b,0),columnWidths:[labelWidth,127,143],values});
      t.styleOptions={headerRow:false,bandedRows:false};t.borders.assign({style:'solid',fill:'#CCD3CD',width:1});
      for(let r=0;r<values.length;r++) {
        t.rows[r].height=heights[r];
        for(let c=0;c<3;c++) {
          const cell=t.getCell(r,c);cell.fill=r===0?COLOR.green:'#FFFFFF';
          cell.text.style={typeface:FONT,fontSize:r?19:17,bold:!r||c===2,color:r?COLOR.ink:'#FFFFFF',verticalAlignment:'middle'};
        }
        if(r) {
          const color=rows[r-1].color,cell=t.getCell(r,0);
          cell.fill=color.hex;
          const rgb=[1,3,5].map(k=>parseInt(color.hex.slice(k,k+2),16)/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4);
          const l=rgb[0]*.2126+rgb[1]*.7152+rgb[2]*.0722;
          cell.text.style={typeface:FONT,fontSize:19,color:l>.179?'#000000':'#FFFFFF',verticalAlignment:'middle'};
        }
      }
      const noteLines=wrapLines(sample.observation,INNER-80,19);
      if(!i && noteLines.length<=2)noteLines.forEach((line,n)=>addText(s,line,MARGIN,617+n*25,INNER-80,19,{color:COLOR.muted}));
    }
    if(wrapLines(sample.observation,INNER-80,19).length>2)
      prose('样车外观观察',sample.model,[[sample.id,sample.observation]],evidence);
  }
  const kinds=[
    ['availability','目录可选率','分母是来源覆盖的配置或条目，可同时提供多种颜色。'],
    ['allocation','公布配额','分母是公告范围内的计划分配量。'],
    ['sales','实际销量','分母是该市场、时期和车型范围内可核实的实际销量。']
  ];
  for(const [kind,title,definition] of kinds) {
    const items=data.statistics.filter(v=>v.kind===kind);
    if(!items.length)continue;
    for(const item of items) {
      const ratio=`${number(item.numerator)} / ${number(item.denominator)} ${item.unit} ＝ ${percent(item.pct)}`;
      prose('配色统计 / '+title,item.label,[['比例',ratio],['范围与分母',[item.scope,definition].filter(Boolean).join('\n')],['资料记录',evidenceLabels(item.evidence_ids)]],
        notes(item.evidence_ids,[item.label,item.scope,ratio]));
    }
  }
  const missing=kinds.filter(([k])=>!data.statistics.some(v=>v.kind===k)).map(([,s])=>s);
  const limitBlocks=data.limits.map(s=>['',s]);
  if(missing.length)limitBlocks.push(['定量证据',`本报告没有可核实的${missing.join('、')}数据。`]);
  if(limitBlocks.length)prose('研究边界','资料覆盖与解释限制',limitBlocks,notes([],data.limits));
  return deck;
}

async function main() {
  if(process.argv.length!==4)throw new Error('用法：node render_design_pptx.mjs normalized.json output.pptx');
  const input=path.resolve(process.argv[2]),output=path.resolve(process.argv[3]);
  if(input===output)throw new Error('输入数据与输出 PPTX 的路径必须不同。');
  const data=JSON.parse(await fs.readFile(input,'utf8'));
  const {Presentation,PresentationFile}=await loadArtifactTool();
  const deck=makeDeck(Presentation,data);
  await fs.mkdir(path.dirname(output),{recursive:true});
  // Artifact Tool may write an unrequested .inspect.ndjson next to its output.
  const scratch=await fs.mkdtemp(path.join(path.dirname(output),'.vehicle-design-pptx-'));
  const temp=path.join(scratch,'deck.pptx');
  try {
    await (await PresentationFile.exportPptx(deck)).save(temp);
    await fs.rename(temp,output);
  } finally { await fs.rm(scratch,{recursive:true,force:true}); }
  console.log(`${output} (${deck.slides.items.length} slides)`);
}
main().catch(error=>{console.error(error.stack||String(error));process.exitCode=1;});
