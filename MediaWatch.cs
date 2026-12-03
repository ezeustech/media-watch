using System;
using System.IO;
using System.Linq;
using System.Net;
using System.Web.Script.Serialization;
using System.Collections.Generic;
using Microsoft.Win32;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class MediaWatchWindow : Form {
    WebView2 web; Label loading; string root=AppDomain.CurrentDomain.BaseDirectory; bool ready,closing;
    static readonly int LocalPort=GetPort();
    static string LocalUrl {get{return "http://127.0.0.1:"+LocalPort+"/";}}
    static int GetPort(){int p;return int.TryParse(Environment.GetEnvironmentVariable("MW_PORT"),out p)&&p>=1024&&p<=65535?p:8787;}
    static void ObserveFailure(Task task){task.ContinueWith(t=>{var ignored=t.Exception;},CancellationToken.None,TaskContinuationOptions.OnlyOnFaulted|TaskContinuationOptions.ExecuteSynchronously,TaskScheduler.Default);}
    readonly CancellationTokenSource lifetime=new CancellationTokenSource();
    readonly SemaphoreSlim visibilityGate=new SemaphoreSlim(1,1); int visibilityVersion;
    [DllImport("user32.dll")] static extern bool ReleaseCapture();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,int m,IntPtr w,IntPtr l);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h,int c);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h,int a,ref int value,int size);
    [STAThread] static void Main() {
        bool first; using(var mutex=new Mutex(true,"Local\\Ezeus.MediaWatch.Desktop."+LocalPort,out first)) {
            if(!first){foreach(var p in Process.GetProcessesByName("MediaWatch")){if(p.Id!=Process.GetCurrentProcess().Id&&p.MainWindowHandle!=IntPtr.Zero){ShowWindow(p.MainWindowHandle,9);SetForegroundWindow(p.MainWindowHandle);break;}}return;}
            Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);
            if(LocalPort==8787&&string.IsNullOrEmpty(Environment.GetEnvironmentVariable("MW_STATE_DIR")))try{using(var key=Registry.CurrentUser.CreateSubKey(@"Software\EzeusTech\MediaWatch")){key.SetValue("InstallPath",AppDomain.CurrentDomain.BaseDirectory);}}catch{}
            Application.Run(new MediaWatchWindow());
        }
    }
    MediaWatchWindow(){
        Text="Media Watch";Size=new Size(1240,850);MinimumSize=new Size(740,520);StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.None;BackColor=Color.FromArgb(35,42,53);Padding=new Padding(4);
        if(File.Exists(Path.Combine(root,"MediaWatch.ico")))Icon=new Icon(Path.Combine(root,"MediaWatch.ico"));
        loading=new Label{Dock=DockStyle.Fill,Text="Media Watch\r\nStarting your dashboard…",ForeColor=Color.White,TextAlign=ContentAlignment.MiddleCenter,Font=new Font("Segoe UI",18)};Controls.Add(loading);
        Shown+=async(s,e)=>await Initialize();
        Resize+=async(s,e)=>await UpdateSuspension();
        Move+=(s,e)=>{if(!closing&&IsHandleCreated)MaximizedBounds=Screen.FromControl(this).WorkingArea;};
        FormClosing+=(s,e)=>{
            closing=true;lifetime.Cancel();ready=false;
            try{var bounds=WindowState==FormWindowState.Normal?Bounds:RestoreBounds;
                if(bounds.Width>0&&bounds.Height>0){Directory.CreateDirectory(Path.Combine(root,"state"));File.WriteAllText(Path.Combine(root,"state","window-bounds.txt"),string.Join(",",bounds.Left,bounds.Top,bounds.Width,bounds.Height));}}
            catch(Exception ex){LogError(ex);}
        };
        try{var a=File.ReadAllText(Path.Combine(root,"state","window-bounds.txt")).Split(',').Select(int.Parse).ToArray();if(a.Length==4&&a[2]>0&&a[3]>0){StartPosition=FormStartPosition.Manual;Bounds=FitToScreen(new Rectangle(a[0],a[1],a[2],a[3]));}}
        catch{}
        if(StartPosition!=FormStartPosition.Manual){var area=Screen.PrimaryScreen.WorkingArea;StartPosition=FormStartPosition.Manual;Bounds=FitToScreen(new Rectangle(area.Left+(area.Width-Width)/2,area.Top+(area.Height-Height)/2,Width,Height));}
        MaximizedBounds=Screen.FromRectangle(Bounds).WorkingArea;
    }
    Rectangle FitToScreen(Rectangle wanted){
        var area=Screen.FromRectangle(wanted).WorkingArea;
        int minWidth=Math.Min(740,area.Width),minHeight=Math.Min(520,area.Height);
        MinimumSize=new Size(minWidth,minHeight);
        int width=Math.Min(area.Width,Math.Max(minWidth,wanted.Width)),height=Math.Min(area.Height,Math.Max(minHeight,wanted.Height));
        return new Rectangle(Math.Max(area.Left,Math.Min(wanted.Left,area.Right-width)),Math.Max(area.Top,Math.Min(wanted.Top,area.Bottom-height)),width,height);
    }
    void LogError(Exception ex){try{Directory.CreateDirectory(Path.Combine(root,"state"));File.AppendAllText(Path.Combine(root,"state","desktop-errors.log"),DateTime.Now+" "+ex+Environment.NewLine);}catch{}}
    async Task UpdateSuspension(){
        int version=++visibilityVersion;
        if(!ready||closing||web==null||web.IsDisposed)return;
        await visibilityGate.WaitAsync();
        try{
            if(version!=visibilityVersion||!ready||closing||web.IsDisposed)return;
            if(WindowState==FormWindowState.Minimized){
                await web.CoreWebView2.TrySuspendAsync();
                // A restore may occur while TrySuspendAsync is outstanding.
                if(!closing&&!web.IsDisposed&&WindowState!=FormWindowState.Minimized)web.CoreWebView2.Resume();
            }else web.CoreWebView2.Resume();
        }catch(Exception ex){if(!closing)LogError(ex);}finally{visibilityGate.Release();}
    }
    async Task<bool> MonitorOnline(){
        using(var client=new WebClient()){
            try{
                var fetch=client.DownloadStringTaskAsync(LocalUrl+"api/status");
                if(await Task.WhenAny(fetch,Task.Delay(1500,lifetime.Token))!=fetch){
                    client.CancelAsync();
                    ObserveFailure(fetch);
                    return false;
                }
                string text=await fetch;
                var status=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(text);
                return status.ContainsKey("app")&&Convert.ToString(status["app"])=="media-watch"&&status.ContainsKey("version")&&Convert.ToString(status["version"])=="2.1.0";
            }catch{return false;}
        }
    }
    protected override void OnHandleCreated(EventArgs e){base.OnHandleCreated(e);int corner=2;try{DwmSetWindowAttribute(Handle,33,ref corner,4);}catch{}}
    protected override void WndProc(ref Message m){
        base.WndProc(ref m);
        if(m.Msg==0x84&&WindowState==FormWindowState.Normal){var p=PointToClient(new Point((short)((long)m.LParam&0xffff),(short)(((long)m.LParam>>16)&0xffff)));int b=7;
            int hit=p.Y<b?(p.X<b?13:p.X>Width-b?14:12):p.Y>Height-b?(p.X<b?16:p.X>Width-b?17:15):p.X<b?10:p.X>Width-b?11:0;if(hit!=0)m.Result=(IntPtr)hit;}
    }
    async Task Initialize(){
        try{
            string stateRoot=Environment.GetEnvironmentVariable("MW_STATE_DIR");if(string.IsNullOrEmpty(stateRoot))stateRoot=Path.Combine(root,"state");
            string stopMarker=Path.Combine(stateRoot,"monitor-stop.json");if(File.Exists(stopMarker))File.Delete(stopMarker);
            bool online=await MonitorOnline();if(closing)return;
            if(!online){string python=Path.Combine(root,@"runtime\python\pythonw.exe");if(!File.Exists(python))throw new Exception("The bundled Python runtime is missing. Extract the complete Media Watch ZIP again.");using(var monitor=Process.Start(new ProcessStartInfo(python,"\""+Path.Combine(root,"server.py")+"\""){WorkingDirectory=root,UseShellExecute=false,CreateNoWindow=true,WindowStyle=ProcessWindowStyle.Hidden})){try{monitor.PriorityClass=ProcessPriorityClass.BelowNormal;}catch{}}}
            var deadline=DateTime.UtcNow.AddSeconds(15);
            while(!online&&DateTime.UtcNow<deadline&&!closing){await Task.Delay(250,lifetime.Token);online=await MonitorOnline();}
            if(closing)return;
            if(!online)throw new Exception("The local monitor could not start. Another app or an older Media Watch may be using port "+LocalPort+". Close that instance and retry; see state\\monitor.log for details.");
            web=new WebView2{Dock=DockStyle.Fill,DefaultBackgroundColor=BackColor};Controls.Add(web);web.BringToFront();
            var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(root,"state","webview"));if(closing)return;await web.EnsureCoreWebView2Async(env);if(closing)return;
            web.CoreWebView2.Settings.AreDefaultContextMenusEnabled=false;web.CoreWebView2.Settings.IsStatusBarEnabled=false;web.CoreWebView2.Settings.AreDevToolsEnabled=false;
            web.CoreWebView2.NavigationStarting+=(s,e)=>{Uri u;if(!Uri.TryCreate(e.Uri,UriKind.Absolute,out u)||u.Scheme!="http"||u.Host!="127.0.0.1"||u.Port!=LocalPort){e.Cancel=true;OpenLink(e.Uri);}};
            web.CoreWebView2.NewWindowRequested+=(s,e)=>{e.Handled=true;OpenLink(e.Uri);};
            web.CoreWebView2.WebMessageReceived+=(s,e)=>{if(closing||!e.Source.StartsWith(LocalUrl,StringComparison.Ordinal))return;string command;try{command=e.TryGetWebMessageAsString();}catch{return;}switch(command){case "minimize":WindowState=FormWindowState.Minimized;break;case "maximize":WindowState=WindowState==FormWindowState.Maximized?FormWindowState.Normal:FormWindowState.Maximized;break;case "close":Close();break;case "drag":ReleaseCapture();SendMessage(Handle,0xA1,(IntPtr)2,IntPtr.Zero);break;}};
            ready=true;web.CoreWebView2.Navigate(LocalUrl);loading.Hide();await UpdateSuspension();
        }catch(Exception e){if(closing||IsDisposed)return;if(web!=null&&!web.IsDisposed)web.Hide();loading.Text="Media Watch could not start\r\n"+e.Message;LogError(e);FormBorderStyle=FormBorderStyle.Sizable;}
    }
    void OpenLink(string value){Uri u;if(Uri.TryCreate(value,UriKind.Absolute,out u)&&(u.Scheme=="http"||u.Scheme=="https")){try{Process.Start(new ProcessStartInfo(u.AbsoluteUri){UseShellExecute=true});}catch(Exception ex){LogError(ex);}}}
}
