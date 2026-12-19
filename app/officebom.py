"""Deliver a measured BOM through a separate live Microsoft Excel instance."""
import pythoncom,win32com.client as com,io,math
from collections import Counter
import desktop as d
from projectstate import Rebuild
def rows(parts):
    kinds=Counter(tuple(x[:4]) for x in parts)
    return [tuple(['P%02d'%i,'长方体' if k[0]=='box' else '圆柱',*k[1:],n]) for i,(k,n) in enumerate(kinds.items(),1)]
def volume(parts):
    return sum((a*b if k=='box' else math.pi*(a/2)**2)*c/1000 for k,a,b,c,*_ in parts)
def export(j,folder,parts):
    pythoncom.CoInitialize()
    wb=app=None;owned=False
    try:
        before=set()
        d.gui.EnumWindows(lambda h,_:before.add(d.pid(h)) if d.gui.GetClassName(h)=='XLMAIN' else None,None)
        app=com.DispatchEx('Excel.Application')
        if d.pid(app.Hwnd) in before or app.Workbooks.Count:raise d.Halt('无法取得独立 Excel 实例。')
        owned=True
        app.AutomationSecurity=3;app.EnableEvents=False;app.DisplayAlerts=False
        wb=app.Workbooks.Add(-4167);sh=wb.Worksheets(1);sh.Name='零件明细'
        groups=rows(parts);n=len(groups);end=n+4
        sh.Range('A1:H1').Merge();sh.Range('A1').Value='装配核对  /  零件明细'
        sh.Range('A2:H2').Merge();sh.Range('A2').Value='单位为毫米。圆柱的 X 和 Y 均为直径。体积按理想实心几何体计算，未扣除重叠。'
        sh.Range('A4:H4').Value=(('编号','几何形状','X 尺寸','Y 尺寸','Z 尺寸','数量','单件 cm³','合计 cm³'),)
        sh.Range('A5:F'+str(end)).Value=tuple(groups)
        for i in range(5,end+1):
            sh.Range(f'G{i}').Formula=f'=IF(B{i}="圆柱",PI()*(C{i}/2)^2,C{i}*D{i})*E{i}/1000'
            sh.Range(f'H{i}').Formula=f'=F{i}*G{i}'
        sh.Range(f'A{end+1}').Value='合计'
        for col in 'FH':sh.Range(f'{col}{end+1}').Formula=f'=SUM({col}5:{col}{end})'
        sh.Range(f'G5:H{end+1}').NumberFormat='#,##0.000'
        r=sh.Range(f'A1:H{end+1}');r.Font.Name='Microsoft YaHei';r.Font.Size=11;r.RowHeight=26;r.ColumnWidth=15
        sh.Range('G4:H4').ColumnWidth=19
        r.HorizontalAlignment=-4108
        sh.Range('A1:H2').HorizontalAlignment=-4131
        sh.Range('A1').Font.Size=18;sh.Rows(1).RowHeight=42
        sh.Range('A2').Font.Size=10;sh.Range('A2').Font.Color=0x735142
        for addr in ['A1:H1','A4:H4']:
            g=sh.Range(addr);g.Interior.Color=0x533D19;g.Font.Color=0xffffff;g.Font.Bold=True
        for i in range(5,end+1,2):sh.Range(f'A{i}:H{i}').Interior.Color=0xFAF7F0
        sh.Range(f'A{end+1}:H{end+1}').Interior.Color=0xDDEED8;sh.Range(f'A{end+1}:H{end+1}').Font.Bold=True
        sh.Range(f'C5:F{end}').Font.Color=0xB86613
        app.ActiveWindow.DisplayGridlines=False
        app.CalculateFull()
        j.check(False)
        dst=str((folder/'零件明细.xlsx').resolve())
        wb.SaveAs(dst,51);wb.Close(False);wb=None
        wb=app.Workbooks.Open(dst,UpdateLinks=0,ReadOnly=True)
        t=wb.Worksheets(1)
        if t.Range(f'F{end+1}').Value2!=len(parts) or not math.isclose(t.Range(f'H{end+1}').Value2,volume(parts),abs_tol=1e-6):
            raise Rebuild('Excel 重开后合计不符。')
    finally:
        try:
            if owned:
                if wb is not None:wb.Close(False)
                if not app.Workbooks.Count:app.Quit()
        finally:pythoncom.CoUninitialize()
def verify(data,parts):
    from openpyxl import load_workbook
    try:
        wb=load_workbook(io.BytesIO(data['零件明细.xlsx']),read_only=True,data_only=True)
        try:
            table=list(wb.active.values)
            if [tuple(row[:6]) for row in table[4:-1]]!=rows(parts) or table[-1][5]!=len(parts) or abs(table[-1][7]-volume(parts))>1e-6:raise ValueError()
        finally:wb.close()
    except Exception as ex:raise Rebuild('明细表内容不符') from ex

