using System;
using System.Diagnostics;
using System.IO;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

static class Studio
{
    static readonly string Home = AppDomain.CurrentDomain.BaseDirectory;
    static readonly bool Portable = File.Exists(Path.Combine(Home, "portable.mode"));
    static readonly string Data = Portable ? Path.Combine(Home, "data") :
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "Symbiosis Migration Studio", "data");
    static Process server;
    static Uri origin;

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        var main = Window();
        main.Shown += async delegate {
            try {
                Directory.CreateDirectory(Data);
                string python = Path.Combine(Home, "runtime", "python", "python.exe");
                var start = new ProcessStartInfo(python) {
                    Arguments = "-B -X utf8 -m symbiosis --no-browser --desktop-host --data \"" + Data + "\"" +
                        (File.Exists(Path.Combine(Home, "Symbiosis.exe")) ? " --portable" : "") +
                        (Array.IndexOf(args, "--allow-scripts") >= 0 ? " --allow-scripts" : "") +
                        (Array.IndexOf(args, "--no-scheduler") >= 0 ? " --no-scheduler" : ""),
                    WorkingDirectory = Home,
                    CreateNoWindow = true, UseShellExecute = false,
                    RedirectStandardOutput = true, RedirectStandardInput = true
                };
                server = Process.Start(start);
                string line;
                while ((line = await server.StandardOutput.ReadLineAsync()) != null &&
                       !line.StartsWith("http://127.0.0.1:8765/#")) { }
                if (line == null) throw new Exception("Check port 8765 and the Python runtime.\nProveri port 8765 i Python okruženje.");
                DrainOutput(server);
                origin = new Uri(line);
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Data,"browser"));
                await Open(main,env,origin);
                server.Exited += delegate { if (!main.IsDisposed && main.IsHandleCreated) main.BeginInvoke(new Action(main.Close)); };
                server.EnableRaisingEvents = true;
            } catch (Exception ex) { MessageBox.Show(ex.Message,"Symbiosis Migration Studio"); main.Close(); }
        };
        Application.Run(main);
        if (server != null && !server.HasExited) {
            server.StandardInput.Close();
            server.WaitForExit(10000);
        }
    }

    static async void DrainOutput(Process service)
    {
        try { while (await service.StandardOutput.ReadLineAsync() != null) { } }
        catch (IOException) { }
    }

    static Form Window()
    {
        return new Form { Text="Symbiosis Migration Studio", Width=1420, Height=930,
            StartPosition=FormStartPosition.CenterScreen,
            Icon=System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath) };
    }

    static bool Allowed(Uri target)
    {
        return target != null && target.Scheme == origin.Scheme &&
            target.Host == origin.Host && target.Port == origin.Port;
    }

    static async Task Open(Form window, CoreWebView2Environment env, Uri url)
    {
        var browser = new WebView2 { Dock=DockStyle.Fill };
        window.Controls.Add(browser);
        await browser.EnsureCoreWebView2Async(env);
        var web = browser.CoreWebView2;
        web.NavigationStarting += (sender,e) => {
            Uri next;
            e.Cancel = !Uri.TryCreate(e.Uri,UriKind.Absolute,out next) || !Allowed(next);
        };
        web.NewWindowRequested += async (sender,e) => {
            e.Handled = true;
            Uri next;
            if (!Uri.TryCreate(e.Uri,UriKind.Absolute,out next) || !Allowed(next)) return;
            var child=Window();
            child.Show(window);
            try { await Open(child,env,next); }
            catch (Exception ex) { child.Close(); MessageBox.Show(ex.Message); }
        };
        web.Navigate(url.AbsoluteUri);
    }
}
