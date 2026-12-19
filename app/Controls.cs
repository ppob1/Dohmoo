using System;
using System.Text;
using System.Windows;
using System.Windows.Automation;
using System.Runtime.InteropServices;
using System.Collections.Generic;
using System.Web.Script.Serialization;

class Controls {
  [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr value);
  static readonly JavaScriptSerializer Enc=new JavaScriptSerializer();
  static readonly ControlType[] Roles={ControlType.Button, ControlType.Hyperlink,ControlType.ListItem,ControlType.TabItem,ControlType.CheckBox,ControlType.RadioButton,ControlType.Edit,ControlType.ComboBox,ControlType.MenuItem,ControlType.TreeItem,ControlType.SplitButton,ControlType.DataItem,ControlType.Document,ControlType.Spinner,ControlType.Slider};
  static readonly AutomationProperty[] Fields={AutomationElement.NameProperty,AutomationElement.ControlTypeProperty,AutomationElement.BoundingRectangleProperty,AutomationElement.IsPasswordProperty,AutomationElement.IsEnabledProperty,AutomationElement.HasKeyboardFocusProperty,AutomationElement.AutomationIdProperty};
  static object Target(AutomationElement el,bool cached){
    var data=cached?el.Cached:el.Current;
    Rect r=data.BoundingRectangle;
    string name=data.IsPassword?"密码":data.Name??"";
    name=name.Replace("\r"," ").Replace("\n"," ").Trim();
    if(name.Length>80)name=name.Substring(0,80);
    string type=data.ControlType.ProgrammaticName.Replace("ControlType.","");
    return new {name=name,role=type,secret=data.IsPassword,focus=data.HasKeyboardFocus,enabled=data.IsEnabled,x=(int)r.Left,y=(int)r.Top,w=(int)r.Width,h=(int)r.Height};
  }
  static object Read(string s){
    if(s.StartsWith("doc ")||s.StartsWith("selection ")){
      var parts=s.Split(' ');
      var root=AutomationElement.FromHandle(new IntPtr(long.Parse(parts[1])));
      var docs=root.FindAll(TreeScope.Descendants,new AndCondition(
          new PropertyCondition(AutomationElement.ControlTypeProperty,ControlType.Document),
          new PropertyCondition(AutomationElement.IsOffscreenProperty,false)));
      foreach(AutomationElement doc in docs){
        if(doc.Current.IsPassword)continue;
        object value;
        if(!doc.TryGetCurrentPattern(TextPattern.Pattern,out value))continue;
        var pat=(TextPattern)value;
        var sel=parts[0]=="selection"?pat.GetSelection():null;
        var text=sel==null?pat.DocumentRange.GetText(2001):(sel.Length>0?sel[0].GetText(2001):"");
        return new {text=text,control=Target(doc,false)};
      }
      return null;
    }
    if(s=="focus")return Target(AutomationElement.FocusedElement,false);
    if(s.StartsWith("point ")){
      var p=s.Split(' ');return Target(AutomationElement.FromPoint(new Point(int.Parse(p[1]),int.Parse(p[2]))),false);
    }
    bool navigation=s.StartsWith("nav ");
    if(navigation)s=s.Substring(4);
    var el=AutomationElement.FromHandle(new IntPtr(long.Parse(s)));
    var rules=new List<Condition>();
    foreach(var role in Roles)if(!navigation||role!=ControlType.DataItem)rules.Add(new PropertyCondition(AutomationElement.ControlTypeProperty,role));
    var filter=new AndCondition(new OrCondition(rules.ToArray()),new PropertyCondition(AutomationElement.IsOffscreenProperty,false));
    var req=new CacheRequest{TreeScope=TreeScope.Element,AutomationElementMode=AutomationElementMode.None};
    foreach(var f in Fields)req.Add(f);
    var answer=new List<object>();
    using(req.Activate()){
      var found=el.FindAll(TreeScope.Descendants,filter);
      foreach(AutomationElement e in found){
        try{
          var r=e.Cached.BoundingRectangle;
          if(!r.IsEmpty&&r.Width>=6&&r.Height>=6)answer.Add(Target(e,true));
        }catch{}
        if(answer.Count>=400)break;
      }
    }
    return answer;
  }
  [MTAThread] static void Main(){
    try{SetProcessDpiAwarenessContext(new IntPtr(-4));}catch{}
    Console.InputEncoding=new UTF8Encoding(false);Console.OutputEncoding=new UTF8Encoding(false);
    string s;
    while((s=Console.ReadLine())!=null){
      try{Console.WriteLine(Enc.Serialize(Read(s)));}
      catch(Exception){Console.WriteLine("null");}
    }
  }
}
