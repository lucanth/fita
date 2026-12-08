// Fita launcher: starts the bundled Python (runtime\pythonw.exe) with app\ui.py, passing any files
// dropped on the exe or chosen with "Open with". Build: launcher\build.ps1 (uses the C# compiler that
// ships with Windows; no SDK needed).
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

[assembly: System.Reflection.AssemblyTitle("Fita")]
[assembly: System.Reflection.AssemblyProduct("Fita")]
[assembly: System.Reflection.AssemblyDescription("Download, convert, compress and transcribe media")]
[assembly: System.Reflection.AssemblyVersion("1.0.0.0")]

static class Launcher
{
    static string Quote(string value)
    {
        // Windows command-line quoting rules (CommandLineToArgvW).
        var result = new StringBuilder("\"");
        int slashes = 0;
        foreach (char c in value)
        {
            if (c == '\\') { slashes++; continue; }
            if (c == '"') { result.Append('\\', slashes * 2 + 1); }
            else { result.Append('\\', slashes); }
            slashes = 0;
            result.Append(c);
        }
        result.Append('\\', slashes * 2);
        return result.Append('"').ToString();
    }

    [STAThread]
    static int Main(string[] args)
    {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string python = Path.Combine(root, "runtime", "pythonw.exe");
        string script = Path.Combine(root, "app", "ui.py");
        if (!File.Exists(python) || !File.Exists(script))
        {
            MessageBox.Show("Arquivos do Fita não encontrados.\nExtraia o zip inteiro e abra o Fita.exe de dentro da pasta.\n\n" +
                            "Fita files are missing. Extract the whole zip and run Fita.exe from inside the folder.",
                            "Fita", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
        var arguments = new StringBuilder(Quote(script));
        foreach (string arg in args) arguments.Append(' ').Append(Quote(arg));
        var info = new ProcessStartInfo(python, arguments.ToString())
        {
            WorkingDirectory = root,
            UseShellExecute = false,
        };
        Process.Start(info);
        return 0;
    }
}
