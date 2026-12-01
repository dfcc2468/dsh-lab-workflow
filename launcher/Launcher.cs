using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

public class LabLauncher : Form
{
    private static string BaseDir;
    private static string DshExe;
    private static string BinPath;
    private static string Workspace;
    private static string Task;
    private static string LogFile;

    private Label lblInfo;
    private Button btnStart;
    private TextBox txtLog;
    private bool running;

    [STAThread]
    public static void Main(string[] args)
    {
        BaseDir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        LoadConfig();

        bool silent = Array.IndexOf(args, "--run") >= 0;
        string cliTask = null;
        for (int i = 0; i < args.Length - 1; i++)
        {
            if (args[i] == "--task") cliTask = args[i + 1];
        }
        if (cliTask != null) Task = cliTask;

        if (silent)
        {
            int code = RunOnce();
            Environment.Exit(code);
        }
        Application.Run(new LabLauncher());
    }

    private static void LoadConfig()
    {
        string file = Path.Combine(BaseDir, "launcher.json");
        DshExe = Environment.GetEnvironmentVariable("DSH_EXE");
        BinPath = Environment.GetEnvironmentVariable("DSH_BIN");
        Workspace = BaseDir;
        Task = "按 lab-workflow 技能处理 待完成 目录下的所有作业文档：建档、解析、解题与截图、填写报告、回检、归档；完成后输出归档摘要。";

        if (File.Exists(file))
        {
            string json = File.ReadAllText(file, Encoding.UTF8);
            string v = JsonValue(json, "dshExe"); if (!String.IsNullOrEmpty(v)) DshExe = v;
            v = JsonValue(json, "bin"); if (!String.IsNullOrEmpty(v)) BinPath = v;
            v = JsonValue(json, "workspace"); if (!String.IsNullOrEmpty(v)) Workspace = v;
            v = JsonValue(json, "task"); if (!String.IsNullOrEmpty(v)) Task = v;
        }
        if (DshExe == null) DshExe = "";
        if (BinPath == null) BinPath = "";
        LogFile = Path.Combine(Workspace, "_work", "launcher.log");
    }

    private static string JsonValue(string json, string key)
    {
        Match m = Regex.Match(json, "\"" + Regex.Escape(key) + "\"\\s*:\\s*\"([^\"]*)\"");
        return m.Success ? m.Groups[1].Value : null;
    }

    private static string ReadApiKey()
    {
        string env = Environment.GetEnvironmentVariable("DEEPSEEK_API_KEY");
        if (!String.IsNullOrEmpty(env)) return env;
        try
        {
            string home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            string file = Path.Combine(home, ".dsh", ".credentials.yaml");
            if (!File.Exists(file)) return null;
            string text = File.ReadAllText(file, Encoding.UTF8);
            Match m = Regex.Match(text, "refs:\\s*[\\r\\n]+\\s*DEEPSEEK_API_KEY:\\s*(\\S+)");
            return m.Success ? m.Groups[1].Value : null;
        }
        catch
        {
            return null;
        }
    }

    private static string[] InboxFiles()
    {
        string inbox = Path.Combine(Workspace, "待完成");
        if (!Directory.Exists(inbox)) return new string[0];
        return Directory.GetFiles(inbox);
    }

    private static int RunOnce()
    {
        try { Console.OutputEncoding = Encoding.UTF8; } catch { }
        string[] files = InboxFiles();
        Console.WriteLine("workspace: " + Workspace);
        Console.WriteLine("收件区文件: " + files.Length);
        if (files.Length == 0)
        {
            Console.WriteLine("收件区为空，未启动。");
            return 0;
        }
        return RunTask(files.Length, delegate(string line) { Console.WriteLine(line); });
    }

    private static int RunTask(int count, Action<string> sink)
    {
        string key = ReadApiKey();
        if (String.IsNullOrEmpty(key))
        {
            sink("找不到 DEEPSEEK_API_KEY（.credentials.yaml 或环境变量），无法调用模型。");
            return 2;
        }
        if (!File.Exists(DshExe)) { sink("找不到 DSH：请在 launcher.json 里配置 dshExe"); return 3; }
        if (String.IsNullOrEmpty(BinPath)) { sink("请在 launcher.json 里配置 bin"); return 4; }

        string args = "\"" + BinPath + "\" headless --permission-mode danger-full-access --approval-policy never \"" + Task.Replace("\"", "'") + "\"";
        ProcessStartInfo psi = new ProcessStartInfo();
        psi.FileName = DshExe;
        psi.Arguments = args;
        psi.WorkingDirectory = Workspace;
        psi.UseShellExecute = false;
        psi.CreateNoWindow = true;
        psi.RedirectStandardOutput = true;
        psi.RedirectStandardError = true;
        psi.EnvironmentVariables["ELECTRON_RUN_AS_NODE"] = "1";
        psi.EnvironmentVariables["DEEPSEEK_API_KEY"] = key;
        psi.StandardOutputEncoding = Encoding.UTF8;
        psi.StandardErrorEncoding = Encoding.UTF8;

        Directory.CreateDirectory(Path.GetDirectoryName(LogFile));
        StreamWriter log = new StreamWriter(LogFile, true, new UTF8Encoding(false));
        log.WriteLine("==== " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + " 开始，收件区 " + count + " 个文件 ====");

        try
        {
            Process p = Process.Start(psi);
            p.OutputDataReceived += delegate(object s, DataReceivedEventArgs e)
            {
                if (e.Data != null) { sink(e.Data); log.WriteLine(e.Data); }
            };
            p.ErrorDataReceived += delegate(object s, DataReceivedEventArgs e)
            {
                if (e.Data != null) { sink(e.Data); log.WriteLine("[stderr] " + e.Data); }
            };
            p.BeginOutputReadLine();
            p.BeginErrorReadLine();
            p.WaitForExit();
            sink("退出码: " + p.ExitCode);
            log.WriteLine("==== 结束，退出码 " + p.ExitCode + " ====");
            return p.ExitCode;
        }
        catch (Exception ex)
        {
            sink("启动失败: " + ex.Message);
            log.WriteLine("[exception] " + ex.Message);
            return 5;
        }
        finally
        {
            log.Close();
        }
    }

    public LabLauncher()
    {
        Text = "作业启动器";
        Width = 860;
        Height = 600;
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Microsoft YaHei UI", 9F);

        lblInfo = new Label();
        lblInfo.SetBounds(16, 12, 820, 60);
        lblInfo.Text = "工作区: " + Workspace + "\n收件区: " + InboxFiles().Length + " 个文件。把文件放进 待完成 后点“开始处理”。";
        Controls.Add(lblInfo);

        btnStart = new Button();
        btnStart.Text = "开始处理";
        btnStart.SetBounds(16, 80, 120, 34);
        btnStart.Click += delegate { OnStart(); };
        Controls.Add(btnStart);

        Button btnRefresh = new Button();
        btnRefresh.Text = "刷新";
        btnRefresh.SetBounds(146, 80, 80, 34);
        btnRefresh.Click += delegate { RefreshInfo(); };
        Controls.Add(btnRefresh);

        Button btnOpen = new Button();
        btnOpen.Text = "打开已完成";
        btnOpen.SetBounds(236, 80, 100, 34);
        btnOpen.Click += delegate
        {
            string done = Path.Combine(Workspace, "已完成");
            if (Directory.Exists(done)) Process.Start("explorer.exe", done);
        };
        Controls.Add(btnOpen);

        txtLog = new TextBox();
        txtLog.Multiline = true;
        txtLog.ScrollBars = ScrollBars.Vertical;
        txtLog.ReadOnly = true;
        txtLog.SetBounds(16, 126, 820, 420);
        Controls.Add(txtLog);

        FormClosing += delegate(object s, FormClosingEventArgs e)
        {
            if (running) { e.Cancel = true; MessageBox.Show("正在处理，等它结束再关。"); }
        };
    }

    private void RefreshInfo()
    {
        lblInfo.Text = "工作区: " + Workspace + "\n收件区: " + InboxFiles().Length + " 个文件。把文件放进 待完成 后点“开始处理”。";
    }

    private void OnStart()
    {
        if (running) return;
        string[] files = InboxFiles();
        if (files.Length == 0)
        {
            MessageBox.Show("待完成 里没有文件，先放进去再点。", "作业启动器");
            RefreshInfo();
            return;
        }
        running = true;
        btnStart.Enabled = false;
        txtLog.Clear();
        Append("开始处理 " + files.Length + " 个文件…");
        RefreshInfo();
        System.Threading.ThreadPool.QueueUserWorkItem(delegate
        {
            int code = RunTask(files.Length, delegate(string line) { Append(line); });
            running = false;
            BeginInvoke((Action)delegate
            {
                btnStart.Enabled = true;
                txtLog.AppendText("\r\n==== 结束（退出码 " + code + "），日志: " + LogFile + " ====\r\n");
                RefreshInfo();
            });
        });
    }

    private void Append(string line)
    {
        if (IsDisposed) return;
        if (InvokeRequired)
        {
            BeginInvoke((Action)delegate { Append(line); });
            return;
        }
        txtLog.AppendText(line + "\r\n");
    }
}
