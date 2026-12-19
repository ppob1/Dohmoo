"""Render only values, never model markup, macros, links or formulas."""
import html,io,re,math,os
from pathlib import Path
import desktop as d
def val(v):
    if v is None:return ''
    return str(round(v,6) if isinstance(v,float) else v)
def safe(v):
    return html.escape(val(v))
def grid(t):
    s='<div class="table"><table>'
    for i,row in enumerate(t):
        k='td' if i else 'th'
        s+='<tr>'+''.join('<'+k+'>'+safe(x)+'</'+k+'>' for x in row)+'</tr>'
    return s+'</table></div>'
def report(title,body,tables,sources):
    s='''<!doctype html><html lang="zh-CN"><meta charset=utf-8><meta name=viewport content="width=device-width, initial-scale=1"><title>'''+safe(title)+'''</title><style>
    *{box-sizing:border-box}body{background:#f4f7fa;margin:0;color:#142b40;font:17px/1.8 "Microsoft YaHei",sans-serif}main{padding:5vw;max-width:1220px;margin:auto}small{color:#08766b;letter-spacing:3px;font-weight:bold}h1{font-size:clamp(26px,4vw,45px);line-height:1.35}p{white-space:pre-line;max-width:55em}article{margin:30px 0;background:white;border:1px solid #d5e0ea;border-radius:14px;overflow:hidden}h2{font-size:19px;padding:0 20px}.table{overflow:auto}table{width:100%;font-size:15px;border-collapse:collapse}td,th{padding:13px 16px;text-align:right;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{background:#173753;color:white}tr:nth-child(odd){background:#e8f2f6}footer{font-size:14px;color:#456475;overflow-wrap:anywhere}</style><main><small>DOHMOO　 /　 本地分析</small>'''
    s+='<h1>'+safe(title)+'</h1><p>'+safe(body)+'</p>'
    for k,t in tables.items():s+='<article><h2>'+safe(k)+'</h2>'+grid(t)+'</article>'
    return (s+'<footer>项目来源　'+safe(' · '.join(sources))+'</footer></main></html>').encode('utf8')
def excel(j,folder,tables):
    import pythoncom,win32com.client as com
    pythoncom.CoInitialize()
    wb=app=None;owned=False
    try:
        before=set()
        d.gui.EnumWindows(lambda h,_:before.add(d.pid(h)) if d.gui.GetClassName(h)=='XLMAIN' else None,None)
        app=com.DispatchEx('Excel.Application')
        if d.pid(app.Hwnd) in before or app.Workbooks.Count:raise d.Halt('不能取得独立 Excel 实例。')
        owned=True;app.AutomationSecurity=3;app.EnableEvents=False;app.DisplayAlerts=False
        wb=app.Workbooks.Add(-4167)
        for i,(name,table) in enumerate(reversed(list(tables.items()))):
            j.check(False)
            sh=wb.Worksheets(1) if not i else wb.Worksheets.Add()
            sh.Name=name
            nr=len(table);nc=len(table[0])
            rg=sh.Range(sh.Cells(1,1),sh.Cells(nr,nc))
            rg.Rows(1).NumberFormat='@'
            for k in range(nc):
                if not all(r[k] is None or type(r[k]) in (int,float) and abs(r[k])<1e14 for r in table[1:]):
                    sh.Range(sh.Cells(2,k+1),sh.Cells(nr,k+1)).NumberFormat='@'
            rg.Value2=tuple(tuple(x if x is None or type(x) in (int,float) and abs(x)<1e14 else "'"+val(x) for x in r) for r in table)
            if rg.HasFormula!=False:raise ValueError('拒绝写入公式。')
            rg.Font.Name='Microsoft YaHei';rg.Font.Size=11;rg.RowHeight=27;rg.Interior.Color=0xF9F6F1
            rg.Rows(1).Interior.Color=0x533D19;rg.Rows(1).Font.Color=0xffffff;rg.Rows(1).Font.Bold=True;rg.Rows(1).RowHeight=34
            rg.AutoFilter();rg.Columns.AutoFit()
            for k in range(1,nc+1):
                col=rg.Columns(k);col.ColumnWidth=min(65,max(17,col.ColumnWidth+3))
            rg.WrapText=True;rg.Rows.AutoFit()
            sh.Activate();app.ActiveWindow.SplitRow=1;app.ActiveWindow.FreezePanes=True
        wb.Worksheets(1).Activate()
        dst=folder/'分析结果.xlsx';wb.SaveAs(str(dst.resolve()),51);wb.Close(False);wb=None
        return dst.read_bytes()
    finally:
        try:
            if owned:
                if wb is not None:wb.Close(False)
                if not app.Workbooks.Count:app.Quit()
        finally:pythoncom.CoUninitialize()
def verify(b,tables):
    from openpyxl import load_workbook
    wb=load_workbook(io.BytesIO(b),read_only=True)
    try:
        if wb.sheetnames!=list(tables):raise ValueError('输出表名不一致'+str(wb.sheetnames))
        for name,table in tables.items():
            rows=list(wb[name].rows)
            if len(rows)!=len(table):raise ValueError('Excel 行数不一致')
            for a,r in zip(rows,table):
                if len(a)!=len(r):raise ValueError('Excel 列数不一致')
                for x,y in zip(a,r):
                    if x.data_type=='f':raise ValueError('含未授权公式')
                    if type(x.value) in (int,float) and type(y) in (int,float) and math.isclose(x.value,y,rel_tol=1e-12,abs_tol=1e-12):continue
                    if val(x.value)!=val(y):raise ValueError('Excel 值不一致 '+x.coordinate)
    finally:wb.close()
