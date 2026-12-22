& {
  # Paste the whole block into 64-bit Windows PowerShell with one trackpad open.
  # Only the local summary is printed. No keystrokes, input data or paths are printed.
  $ErrorActionPreference = 'Stop'
  if ($env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -or [IntPtr]::Size -ne 8) {
    'Please use 64-bit Windows PowerShell on an x64 PC.'
    return
  }
  $session = [Diagnostics.Process]::GetCurrentProcess().SessionId
  $copies = @(Get-Process -Name templot_5 -ErrorAction SilentlyContinue |
    Where-Object { $_.SessionId -eq $session })
  if ($copies.Count -ne 1) { 'Please run one copy of templot_5.exe.'; return }
  $p = $copies[0]
  try {
    if (!$p.Path) { 'Cannot check the EXE. Run both programs as the same user.'; return }
    $hash = (Get-FileHash -LiteralPath $p.Path -Algorithm SHA256).Hash
    $os = Get-CimInstance Win32_OperatingSystem
    $n = (Get-CimInstance Win32_ComputerSystem).NumberOfLogicalProcessors
    $cpu = (Get-CimInstance Win32_Processor).Name -join ', '
    $parentId = (Get-CimInstance Win32_Process -Filter "ProcessId = $($p.Id)").ParentProcessId
    $parent = Get-Process -Id $parentId -ErrorAction SilentlyContinue
    $launcher = 'unknown'
    if ($parent -and $parent.StartTime -and $parent.StartTime -le $p.StartTime) {
      $launcher = switch ($parent.ProcessName) {
        'lazarus'      { 'Lazarus' }
        'startlazarus' { 'StartLazarus' }
        'explorer'     { 'Windows Explorer' }
        default        { 'other' }
      }
    }
    if (-not ('TemplotInputV1' -as [type])) {
      Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;

public static class TemplotInputV1 {
    [DllImport("kernel32")] static extern IntPtr OpenProcess(int rights, bool inherit, int pid);
    [DllImport("kernel32")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32")] static extern IntPtr GetCurrentProcess();
    [DllImport("kernel32")] static extern bool ReadProcessMemory(IntPtr process, IntPtr address,
        [Out] byte[] bytes, IntPtr size, out IntPtr count);
    [DllImport("kernel32")] static extern bool DuplicateHandle(IntPtr process, IntPtr source,
        IntPtr current, out IntPtr copy, int access, bool inherit, int options);
    [DllImport("kernel32")] static extern int GetFileType(IntPtr h);
    [DllImport("kernel32")] static extern bool GetConsoleMode(IntPtr h, out int mode);
    [DllImport("ntdll")] static extern int NtQueryInformationProcess(IntPtr process,
        int kind, [Out] IntPtr[] data, int size, out int returned);
    [DllImport("ntdll")] static extern int NtQueryObject(IntPtr h,
        int kind, IntPtr data, int size, out int returned);

    // Two pointer-sized fields only. A failed read must never count as a null handle.
    static IntPtr Field(IntPtr process, IntPtr address, int offset, int width) {
        byte[] bytes = new byte[width];
        IntPtr count;
        if (address == IntPtr.Zero || !ReadProcessMemory(process, IntPtr.Add(address, offset),
                bytes, (IntPtr)width, out count) || count.ToInt64() != width)
            throw new InvalidOperationException();
        long value = width == 4 ? (long)BitConverter.ToUInt32(bytes, 0) : BitConverter.ToInt64(bytes, 0);
        return new IntPtr(value);
    }

    // Check character devices only. Never query pipe names or consume input.
    static string CharacterDevice(IntPtr copy) {
        int mode;
        if (GetConsoleMode(copy, out mode)) return "console";
        const int size = 4096;
        IntPtr buffer = Marshal.AllocHGlobal(size);
        try {
            int returned;
            if (NtQueryObject(copy, 1, buffer, size, out returned) == 0 && returned >= 16) {
                int length = (ushort)Marshal.ReadInt16(buffer);
                IntPtr name = Marshal.ReadIntPtr(buffer, 8);
                long offset = name.ToInt64() - buffer.ToInt64();
                if (offset >= 16 && offset <= size - length && length % 2 == 0) {
                    string path = Marshal.PtrToStringUni(name, length / 2);
                    if (String.Equals(path, @"\Device\Null", StringComparison.OrdinalIgnoreCase))
                        return "NUL device";
                    if (String.Equals(path, @"\Device\ConDrv", StringComparison.OrdinalIgnoreCase) ||
                        path.StartsWith(@"\Device\ConDrv\", StringComparison.OrdinalIgnoreCase))
                        return "console device";
                }
            }
        } finally { Marshal.FreeHGlobal(buffer); }
        return "character device (exact type unknown)";
    }

    public static string Describe(Process target) {
        const string unknown = "unknown (could not check)";
        if (IntPtr.Size != 8 || target.SessionId != Process.GetCurrentProcess().SessionId ||
            !String.Equals(target.ProcessName, "templot_5", StringComparison.OrdinalIgnoreCase))
            return unknown;
        // Query information, read fields and copy a handle. Never change the original.
        IntPtr process = OpenProcess(0x400 | 0x10 | 0x40, false, target.Id);
        if (process == IntPtr.Zero) return unknown;
        try {
            if (target.HasExited) return unknown;
            IntPtr[] basic = new IntPtr[6], wow = new IntPtr[1];
            int count;
            if (NtQueryInformationProcess(process, 0, basic, 48, out count) != 0 || count != 48 ||
                NtQueryInformationProcess(process, 26, wow, 8, out count) != 0 || count != 8)
                return unknown;
            // Internal Windows layouts. Use the 32-bit PEB for a WOW64 program.
            int width = wow[0] == IntPtr.Zero ? 8 : 4;
            IntPtr peb = width == 8 ? basic[1] : wow[0];
            IntPtr parameters = Field(process, peb, 4 * width, width);
            IntPtr stdin = Field(process, parameters, 16 + 2 * width, width);
            if (stdin == IntPtr.Zero) return "NULL (no input handle)";
            if (stdin.ToInt64() == -1 || (width == 4 && stdin.ToInt64() == 0xffffffffL))
                return "INVALID_HANDLE_VALUE";
            IntPtr copy;
            if (!DuplicateHandle(process, stdin, GetCurrentProcess(), out copy, 0, false, 2))
                return "present (type unknown)";
            try {
                switch (GetFileType(copy)) {
                    case 1: return "disk file";
                    case 2: return CharacterDevice(copy);
                    case 3: return "pipe";
                    default: return "present (type unknown)";
                }
            } finally { CloseHandle(copy); }
        } catch (InvalidOperationException) {
            return unknown;
        } finally { CloseHandle(process); }
    }
}
'@
    }
    $before = [TemplotInputV1]::Describe($p)
    Write-Host 'Switch back to the trackpad now. Leave it idle for 15 seconds.'
    Start-Sleep -Seconds 5
    $p.Refresh()
    if ($p.HasExited) { 'Templot closed. Please repeat.'; return }
    $start = $p.TotalProcessorTime.TotalSeconds
    $timer = [Diagnostics.Stopwatch]::StartNew()
    Start-Sleep -Seconds 10
    $p.Refresh()
    if ($p.HasExited) { 'Templot closed. Please repeat.'; return }
    $used = $p.TotalProcessorTime.TotalSeconds - $start
    $timer.Stop()
    $after = [TemplotInputV1]::Describe($p)
    if ($before -ne $after) { $after = "changed from $before to $after" }
    $pct = 100 * $used / $timer.Elapsed.TotalSeconds / $n
    "$($os.Caption) build $($os.BuildNumber)"
    "$cpu ($n logical processors)"
    "EXE SHA256  $hash"
    "Parent program  $launcher"
    "Standard input  $after"
    "Templot idle CPU  $([math]::Round($pct,2))%"
  } catch {
    'Check unavailable. Use normal 64-bit Windows PowerShell and keep one trackpad open.'
  }
}
