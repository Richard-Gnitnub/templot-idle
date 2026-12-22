// Synthetic Win32 input fixture. Compile as templot_5.exe with /target:winexe.
// No Templot files are needed. Each process owns its handles until exit.
using System;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;

internal static class TestInput
{
    private const int StdInputHandle = -10;
    private const uint Disk = 1, Character = 2, Pipe = 3;
    private static readonly IntPtr Invalid = new IntPtr(-1);

    [DllImport("kernel32.dll")]
    private static extern bool SetStdHandle(int which, IntPtr handle);

    [DllImport("kernel32.dll")]
    private static extern IntPtr GetStdHandle(int which);

    [DllImport("kernel32.dll")]
    private static extern uint GetFileType(IntPtr handle);

    [DllImport("kernel32.dll")]
    private static extern bool GetConsoleMode(IntPtr handle, out uint mode);

    [DllImport("kernel32.dll")]
    private static extern bool AllocConsole();

    [DllImport("kernel32.dll")]
    private static extern bool FreeConsole();

    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr CreateFile(string path, uint access, uint share,
        IntPtr security, uint disposition, uint flags, IntPtr template);

    [DllImport("kernel32.dll")]
    private static extern bool CreatePipe(out IntPtr read, out IntPtr write,
        IntPtr security, uint size);

    private static IntPtr OpenInput(string path)
    {
        const uint Read = 0x80000000, ShareReadWrite = 3, OpenExisting = 3;
        return CreateFile(path, Read, ShareReadWrite, IntPtr.Zero, OpenExisting, 0, IntPtr.Zero);
    }

    private static int Main(string[] args)
    {
        if (args.Length != 1) return 2;
        string kind = args[0];
        string exe = Assembly.GetExecutingAssembly().Location;
        IntPtr input;
        uint expectedType = 0;
        switch (kind)
        {
            case "absent":
                input = IntPtr.Zero;
                break;
            case "invalid":
                input = Invalid;
                break;
            case "nul":
                input = OpenInput("NUL");
                expectedType = Character;
                break;
            case "console":
                FreeConsole();
                if (!AllocConsole()) return 4;
                input = OpenInput("CONIN$");
                expectedType = Character;
                break;
            case "disk":
                input = OpenInput(exe);
                expectedType = Disk;
                break;
            case "pipe":
                // Hold both raw handles open so the reader never sees end of file.
                IntPtr write;
                if (!CreatePipe(out input, out write, IntPtr.Zero, 0)) return 5;
                expectedType = Pipe;
                break;
            default:
                return 3;
        }
        if (expectedType != 0 && (input == IntPtr.Zero || input == Invalid)) return 6;
        if (!SetStdHandle(StdInputHandle, input)) return 7;
        IntPtr actual = GetStdHandle(StdInputHandle);
        if (actual != input) return 8;
        if (expectedType != 0)
        {
            if (GetFileType(actual) != expectedType) return 9;
            uint mode;
            if (GetConsoleMode(actual, out mode) != (kind == "console")) return 10;
        }

        string marker = Path.Combine(Path.GetDirectoryName(exe), "input-" + kind + ".ready");
        try
        {
            using (File.Open(marker, FileMode.CreateNew, FileAccess.Write, FileShare.Read)) { }
        }
        catch (IOException) { return 11; }
        catch (UnauthorizedAccessException) { return 12; }
        Thread.Sleep(45000);
        return 0;
    }
}
