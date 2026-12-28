"""Runtime XLSX response for activity software. All submitted values are literal cells."""
from collections import Counter
from io import BytesIO
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED
import re

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
OFF = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "application/vnd.openxmlformats-officedocument.spreadsheetml."
LABELS = {"wishes":"匿名心愿","registrations":"报名明细","it":"IT会员核验"}
COLUMNS = {
    "wishes":(["心愿编号","提交时间（北京）","心愿内容"],[16,26,76]),
    "registrations":(["报名编号","提交时间（北京）","姓名","手机号","自报会员","同号笔数","同意版本"],[16,25,20,19,14,14,23]),
    "it":(["报名编号","手机号","自报会员","同号笔数","系统结果（IT填写）","比对提示"],[16,19,15,15,25,28])}

def styles():
    return f'''<styleSheet xmlns="{NS}">
<fonts count="3"><font><sz val="11"/><name val="Microsoft YaHei"/></font>
<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Microsoft YaHei"/></font>
<font><sz val="11"/><color rgb="FF175BA7"/><name val="Microsoft YaHei"/></font></fonts>
<fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FF193B68"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFEAF2FB"/><bgColor indexed="64"/></patternFill></fill>
<fill><patternFill patternType="solid"><fgColor rgb="FFFFEFD3"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="5"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>
{''.join(f'<xf numFmtId="0" fontId="{font}" fillId="{fill}" borderId="0" xfId="0" applyFill="1" applyFont="1" applyAlignment="1"><alignment horizontal="left" vertical="center" wrapText="1" indent="1"/></xf>' for font,fill in [(1,2),(0,0),(0,3),(2,4)])}
</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''

def literal(value):
    return escape(re.sub(r"_(?=x[0-9a-fA-F]{4}_)", "_x005F_",str(value)))

def sheet(headers,widths,records,mode):
    columns="".join(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i,w in enumerate(widths,1))
    out=[f'<worksheet xmlns="{NS}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>{columns}</cols><sheetData>']
    for index,values in enumerate([headers]+records,1):
        height=31 if index==1 else (max(74,18*(values[-1].count("\n")+1)) if mode=="wishes" else 45 if mode=="info" else 32)
        out.append(f'<row r="{index}" ht="{min(400,height)}" customHeight="1">')
        for j,value in enumerate(values):
            col=chr(65+j)
            ref=col+str(index)
            style=1 if index==1 else 4 if mode=="it" and col=="E" else 2+index%2
            tag=f'<c r="{ref}" s="{style}"'
            if value is None and index>1 and mode=="it" and col=="F":
                # Never interpolate user content into the formula.
                f=(f'IF(E{index}="","待核验",IF(OR(E{index}="需复核",AND(E{index}<>"已匹配",E{index}<>"未匹配")),"需复核",'
                   f'IF(OR(C{index}="不确定",C{index}="未填"),"无明确自报",IF(OR(AND(C{index}="是",E{index}="未匹配"),'
                   f'AND(C{index}="否",E{index}="已匹配")),"请人工核对",IF(E{index}="未匹配","未匹配，待确认","自报与系统一致")))))')
                out.append(tag+f' t="str"><f>{escape(f)}</f><v>待核验</v></c>')
            elif isinstance(value,int):
                out.append(tag+f'><v>{value}</v></c>')
            else:
                out.append(tag+' t="inlineStr"><is><t xml:space="preserve">'+literal(value)+'</t></is></c>')
        out.append('</row>')
    out.append('</sheetData>')
    end=len(records)+1
    if mode!="info":
        out.append(f'<autoFilter ref="A1:{chr(64+len(headers))}{end}"/>')
    if mode=="it" and records:
        out.append(f'<dataValidations count="1"><dataValidation type="list" allowBlank="1" showErrorMessage="1" errorTitle="请选择核验结果" error="已匹配、未匹配或需复核" sqref="E2:E{end}"><formula1>"已匹配,未匹配,需复核"</formula1></dataValidation></dataValidations>')
    out.append('</worksheet>')
    return "".join(out)

def download(kind,rows,stamp,start,end):
    title=LABELS[kind]
    info=[["活动","龙凤新天地 · 2027 灵魂之旅 · 与城共燃"],["导出时间（北京）",stamp.strftime("%Y-%m-%d %H:%M:%S")],
          ["提交日期（含首尾）",start+" 至 "+end],["心愿条数" if kind=="wishes" else "报名提交数",len(rows)]]
    if kind=="wishes":
        data=[[r["id"],r["created"],r["wish"]] for r in rows]
        info+=[["口径","每条心愿计一次，未收集身份，不统计人数。仅限活动团队查阅。"]]
    else:
        n=len({r["phone"] for r in rows})
        counts=Counter(r["member"] for r in rows)
        info+=[["去重手机号数",n],["重复提交数",len(rows)-n],["统计口径","同号笔数按导出日期范围统计，自报会员按提交笔数统计。手机号不等于实际人数。"]]
        info+=[["自报会员 · "+m,counts[m]] for m in ("是","否","不确定","未填")]
        if kind=="registrations":
            data=[[r[k] for k in ("id","created","name","phone","member","n","consent")] for r in rows]
            info+=[["使用范围","限本次活动联络与统计。提交报名不等于入选，同号多条须人工确认。"]]
        else:
            data=[[r[k] for k in ("id","phone","member","n")]+["",None] for r in rows]
            info+=[["核验步骤","按手机号在内部会员系统查询，在明细 E 列选择已匹配、未匹配或需复核。F 列自动提示。"],
                   ["未匹配","未确认会员身份，不可据此拒绝报名。重复号码按报名编号逐条保留。"],
                   ["回传方式","仅回传报名编号和系统结果，按值复制到新文件。严禁回传手机号或会员库。"]]
    stream=BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+''.join(f'<Override PartName="/xl/{path}.xml" ContentType="{CT}{t}+xml"/>' for path,t in [('workbook','sheet.main'),('styles','styles'),('worksheets/sheet1','worksheet'),('worksheets/sheet2','worksheet')])+'</Types>')
        z.writestr("_rels/.rels",f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{OFF}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml",f'<workbook xmlns="{NS}" xmlns:r="{OFF}"><sheets><sheet name="{title}" sheetId="1" r:id="rId1"/><sheet name="统计与说明" sheetId="2" r:id="rId2"/></sheets><calcPr calcId="0" fullCalcOnLoad="1"/></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels",f'<Relationships xmlns="{REL}">'+''.join(f'<Relationship Id="rId{i}" Type="{OFF}/{typ}" Target="{path}.xml"/>' for i,(typ,path) in enumerate([("worksheet","worksheets/sheet1"),("worksheet","worksheets/sheet2"),("styles","styles")],1))+'</Relationships>')
        z.writestr('xl/styles.xml',styles())
        z.writestr('xl/worksheets/sheet1.xml',sheet(*COLUMNS[kind],data,kind))
        z.writestr('xl/worksheets/sheet2.xml',sheet(["统计项",title+" · 统计与说明"],[26,78],info,"info"))
    return stream.getvalue()
