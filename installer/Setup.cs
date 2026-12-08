// Fita installer (and uninstaller when compiled with /define:UNINSTALL). Per-user install, no administrator needed:
//   %LOCALAPPDATA%\Programs\Fita, Start Menu shortcut, optional desktop shortcut, entry in "Installed apps".
// Setup.exe carries payload.zip (the portable release) and uninstall.exe as embedded resources.
// Build: installer\build.ps1. Silent: Fita-Setup-X.exe /S   (uninstall: Uninstall.exe /S)
using System;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Fita Setup")]
[assembly: AssemblyProduct("Fita")]
[assembly: AssemblyVersion("1.2.0.0")]

static class Setup
{
    const string Version = "1.2.0";
    const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Fita";
    static readonly string Lang = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName;

    static string T(string pt, string en, string es)
    {
        return Lang == "pt" ? pt : Lang == "es" ? es : en;
    }

    static string InstallDir
    {
        get { return Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA"), "Programs", "Fita"); }
    }

    static string StartMenuLink
    {
        get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Fita.lnk"); }
    }

    static string DesktopLink
    {
        get { return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Fita.lnk"); }
    }

    static void MakeLink(string path, string target, string workDir)
    {
        Type shellType = Type.GetTypeFromProgID("WScript.Shell");
        dynamic shell = Activator.CreateInstance(shellType);
        dynamic link = shell.CreateShortcut(path);
        link.TargetPath = target;
        link.WorkingDirectory = workDir;
        link.IconLocation = target + ",0";
        link.Description = T("Baixar, converter e comprimir mídia", "Download, convert and compress media", "Descargar, convertir y comprimir medios");
        link.Save();
    }

    static void CopyResource(string name, string path)
    {
        using (Stream input = Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
        using (FileStream output = File.Create(path))
            input.CopyTo(output);
    }

    static void Extract(string dir, Action<int> progress)
    {
        string zipPath = Path.Combine(Path.GetTempPath(), "fita-payload-" + Process.GetCurrentProcess().Id + ".zip");
        CopyResource("payload.zip", zipPath);
        try
        {
            using (ZipArchive zip = ZipFile.OpenRead(zipPath))
            {
                int done = 0;
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    // Entries are "Fita/<path>"; drop the top folder. Components downloaded later are never touched.
                    string relative = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                    int cut = relative.IndexOf(Path.DirectorySeparatorChar);
                    relative = cut >= 0 ? relative.Substring(cut + 1) : relative;
                    done++;
                    if (relative.Length == 0 || relative.EndsWith(Path.DirectorySeparatorChar.ToString())) continue;
                    string target = Path.GetFullPath(Path.Combine(dir, relative));
                    if (!target.StartsWith(dir, StringComparison.OrdinalIgnoreCase)) continue;
                    Directory.CreateDirectory(Path.GetDirectoryName(target));
                    entry.ExtractToFile(target, true);
                    progress(done * 100 / zip.Entries.Count);
                }
            }
        }
        finally { File.Delete(zipPath); }
    }

    static void Register(string dir, bool desktop)
    {
        MakeLink(StartMenuLink, Path.Combine(dir, "Fita.exe"), dir);
        if (desktop) MakeLink(DesktopLink, Path.Combine(dir, "Fita.exe"), dir);
        using (RegistryKey key = Registry.CurrentUser.CreateSubKey(UninstallKey))
        {
            key.SetValue("DisplayName", "Fita");
            key.SetValue("DisplayVersion", Version);
            key.SetValue("Publisher", "rajadomesmo");
            key.SetValue("InstallLocation", dir);
            key.SetValue("DisplayIcon", Path.Combine(dir, "Fita.exe"));
            key.SetValue("UninstallString", "\"" + Path.Combine(dir, "Uninstall.exe") + "\"");
            key.SetValue("URLInfoAbout", "https://github.com/rajadomesmo/fita");
            key.SetValue("NoModify", 1, RegistryValueKind.DWord);
            key.SetValue("NoRepair", 1, RegistryValueKind.DWord);
        }
    }

    static void Install(string dir, bool desktop, Action<int> progress)
    {
        Directory.CreateDirectory(dir);
        Extract(dir, progress);
        CopyResource("uninstall.exe", Path.Combine(dir, "Uninstall.exe"));
        Register(dir, desktop);
    }

    static void Uninstall(bool silent)
    {
        string dir = InstallDir;
        using (RegistryKey key = Registry.CurrentUser.OpenSubKey(UninstallKey))
            if (key != null && key.GetValue("InstallLocation") != null) dir = (string)key.GetValue("InstallLocation");
        foreach (Process p in Process.GetProcessesByName("pythonw"))
        {
            try { if (p.MainModule.FileName.StartsWith(dir, StringComparison.OrdinalIgnoreCase)) p.Kill(); } catch { }
        }
        File.Delete(StartMenuLink);
        File.Delete(DesktopLink);
        Registry.CurrentUser.DeleteSubKeyTree(UninstallKey, false);
        // The running Uninstall.exe cannot delete itself: copy it to temp and let that copy remove the folder.
        string self = Assembly.GetExecutingAssembly().Location;
        if (Path.GetDirectoryName(self).Equals(dir.TrimEnd('\\'), StringComparison.OrdinalIgnoreCase))
        {
            string temp = Path.Combine(Path.GetTempPath(), "fita-uninstall-" + Guid.NewGuid().ToString("N") + ".exe");
            File.Copy(self, temp, true);
            Process.Start(new ProcessStartInfo(temp, "/finish \"" + dir + "\"" + (silent ? " /S" : "")) { UseShellExecute = false });
            return;
        }
        Finish(dir, silent);
    }

    static void Finish(string dir, bool silent)
    {
        System.Threading.Thread.Sleep(800);
        if (Directory.Exists(dir))
        {
            // Everything goes to the Recycle Bin (the downloaded components can be several GB).
            Microsoft.VisualBasic.FileIO.FileSystem.DeleteDirectory(dir, Microsoft.VisualBasic.FileIO.UIOption.OnlyErrorDialogs,
                Microsoft.VisualBasic.FileIO.RecycleOption.SendToRecycleBin);
        }
        if (!silent)
            MessageBox.Show(T("O Fita foi removido. A pasta foi para a Lixeira.", "Fita was removed. Its folder went to the Recycle Bin.",
                "Fita se ha quitado. Su carpeta fue a la Papelera."), "Fita");
    }

    [STAThread]
    static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        bool silent = Array.IndexOf(args, "/S") >= 0;
#if UNINSTALL
        int finish = Array.IndexOf(args, "/finish");
        if (finish >= 0 && finish + 1 < args.Length) { Finish(args[finish + 1], silent); return 0; }
        if (!silent && MessageBox.Show(T("Remover o Fita deste PC?", "Remove Fita from this PC?", "¿Quitar Fita de este PC?"), "Fita",
                MessageBoxButtons.YesNo, MessageBoxIcon.Question) != DialogResult.Yes) return 0;
        Uninstall(silent);
        return 0;
#else
        string dir = InstallDir;
        if (silent) { Install(dir, false, delegate { }); return 0; }
        Application.Run(new SetupForm(dir));
        return 0;
#endif
    }

#if !UNINSTALL
    class SetupForm : Form
    {
        readonly string dir;
        readonly CheckBox desktop, launch;
        readonly Button go;
        readonly ProgressBar bar;
        readonly Label status;

        public SetupForm(string dir)
        {
            this.dir = dir;
            Text = T("Instalar o Fita", "Install Fita", "Instalar Fita");
            ClientSize = new Size(500, 330);
            FormBorderStyle = FormBorderStyle.FixedDialog;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            BackColor = Color.FromArgb(10, 17, 20);
            ForeColor = Color.FromArgb(238, 245, 242);
            Font = new Font("Segoe UI", 9.5f);
            try { Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }
            var title = new Label { Text = "Fita", Font = new Font("Segoe UI Semibold", 22f), AutoSize = true, Location = new Point(28, 22) };
            var sub = new Label { Text = T("Baixar, converter, comprimir e transcrever mídia no seu PC.", "Download, convert, compress and transcribe media on your PC.",
                "Descarga, convierte, comprime y transcribe medios en tu PC."), AutoSize = true, ForeColor = Color.FromArgb(131, 153, 160), Location = new Point(30, 70) };
            var where = new Label { Text = T("Será instalado em:", "It will be installed in:", "Se instalará en:") + "\n" + dir, AutoSize = false, Size = new Size(440, 50),
                Location = new Point(30, 112), ForeColor = Color.FromArgb(188, 203, 200) };
            var note = new Label { Text = T("Sem administrador. Os componentes pesados (FFmpeg, transcrição) são baixados na primeira abertura, só o que você escolher.",
                "No administrator needed. Heavy components (FFmpeg, transcription) are downloaded on first run, only what you choose.",
                "Sin administrador. Los componentes pesados (FFmpeg, transcripción) se descargan al abrir por primera vez, solo lo que elijas."),
                AutoSize = false, Size = new Size(440, 44), Location = new Point(30, 164), ForeColor = Color.FromArgb(131, 153, 160) };
            desktop = new CheckBox { Text = T("Criar atalho na área de trabalho", "Create a desktop shortcut", "Crear acceso directo en el escritorio"), AutoSize = true, Location = new Point(30, 220), Checked = true };
            launch = new CheckBox { Text = T("Abrir o Fita ao terminar", "Open Fita when done", "Abrir Fita al terminar"), AutoSize = true, Location = new Point(30, 248), Checked = true };
            go = new Button { Text = T("Instalar", "Install", "Instalar"), Size = new Size(120, 34), Location = new Point(352, 280), FlatStyle = FlatStyle.Flat,
                BackColor = Color.FromArgb(118, 229, 186), ForeColor = Color.FromArgb(5, 32, 24) };
            go.FlatAppearance.BorderSize = 0;
            go.Click += OnInstall;
            bar = new ProgressBar { Location = new Point(30, 288), Size = new Size(300, 14), Visible = false };
            status = new Label { AutoSize = true, Location = new Point(30, 266), Visible = false, ForeColor = Color.FromArgb(188, 203, 200) };
            Controls.AddRange(new Control[] { title, sub, where, note, desktop, launch, go, bar, status });
        }

        void OnInstall(object sender, EventArgs e)
        {
            go.Enabled = desktop.Enabled = launch.Enabled = false;
            bar.Visible = status.Visible = true;
            status.Text = T("Instalando…", "Installing…", "Instalando…");
            var worker = new System.ComponentModel.BackgroundWorker();
            worker.DoWork += delegate { Install(dir, desktop.Checked, delegate (int p) { worker.ReportProgress(p); }); };
            worker.WorkerReportsProgress = true;
            worker.ProgressChanged += delegate (object s, System.ComponentModel.ProgressChangedEventArgs a) { bar.Value = Math.Min(100, a.ProgressPercentage); };
            worker.RunWorkerCompleted += delegate (object s, System.ComponentModel.RunWorkerCompletedEventArgs a)
            {
                if (a.Error != null)
                {
                    MessageBox.Show(a.Error.Message, "Fita", MessageBoxButtons.OK, MessageBoxIcon.Error);
                    Close();
                    return;
                }
                if (launch.Checked) Process.Start(new ProcessStartInfo(Path.Combine(dir, "Fita.exe")) { WorkingDirectory = dir });
                Close();
            };
            worker.RunWorkerAsync();
        }
    }
#endif
}
