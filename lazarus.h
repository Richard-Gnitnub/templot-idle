// Run one prebuilt target through the real IDE on an isolated test desktop.
#include <tlhelp32.h>

typedef struct { DWORD pid; HWND bar; } IDE;

static BOOL CALLBACK ide_window(HWND w, LPARAM arg) {
    IDE *ide = (IDE *)arg;
    char title[260] = "";
    if (owner(w) != ide->pid || !IsWindowVisible(w)) return TRUE;
    GetWindowTextA(w, title, sizeof title);
    if (strstr(title, "LaunchTest") && strstr(title, "Lazarus IDE") &&
        GetMenu(w) && IsWindowEnabled(w)) ide->bar = w;
    return TRUE;
}

static BOOL target_child(DWORD parent, const char *path, PROCESS_INFORMATION *p) {
    HANDLE snapshot = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snapshot == INVALID_HANDLE_VALUE) return FALSE;
    PROCESSENTRY32 entry = {.dwSize = sizeof entry};
    for (BOOL valid = Process32First(snapshot, &entry); valid; valid = Process32Next(snapshot, &entry)) {
        if (entry.th32ParentProcessID != parent || _stricmp(entry.szExeFile, "templot_5.exe")) continue;
        HANDLE handle = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_TERMINATE | SYNCHRONIZE,
                                    FALSE, entry.th32ProcessID);
        if (!handle) continue;
        char image[MAX_PATH];
        DWORD length = sizeof image;
        if (QueryFullProcessImageNameA(handle, 0, image, &length) && !_stricmp(image, path)) {
            p->hProcess = handle;
            p->dwProcessId = entry.th32ProcessID;
            break;
        }
        CloseHandle(handle);
    }
    CloseHandle(snapshot);
    return p->hProcess != NULL;
}

static BOOL launch_ide(const char *exe, const char *path, PROCESS_INFORMATION *ide,
                       PROCESS_INFORMATION *p, const char **stage, STARTUPINFOA *si, HWND console) {
    char dir[MAX_PATH], cmd[2048];
    DWORD len = GetCurrentDirectoryA(sizeof dir, dir);
    *stage = "ide-launch";
    if (!len || len >= sizeof dir) return FALSE;
    int size = snprintf(cmd, sizeof cmd, "\"%s\" \"--pcp=%s\\pcp\" --skip-checks=All "
                        "--debug-close-log --no-splash-screen --force-new-instance --language=en "
                        "\"--debug-log=%s\\ide.log\" \"%s\\launch.lpi\"", exe, dir, dir, dir);
    if (size < 0 || size >= (int)sizeof cmd ||
        !CreateProcessA(exe, cmd, NULL, NULL, console != NULL, 0, NULL, dir, si, ide)) return FALSE;
    CloseHandle(ide->hThread);
    IDE window = {.pid = ide->dwProcessId};
    *stage = "ide-window";
    ULONGLONG deadline = GetTickCount64() + 18000;
    BOOL sent = FALSE;
    while (WaitForSingleObject(ide->hProcess, 300) == WAIT_TIMEOUT && GetTickCount64() < deadline) {
        if (sent) {
            if (target_child(ide->dwProcessId, path, p)) return TRUE;
            continue;
        }
        window.bar = NULL;
        EnumWindows(ide_window, (LPARAM)&window);
        if (!window.bar) continue;
        Sleep(1500);
        if (!IsWindowEnabled(window.bar) || owner(window.bar) != window.pid) continue;
        if (console && !console_snapshot(console, "f9", window.pid, 0)) return FALSE;
        SetForegroundWindow(window.bar);
        LPARAM key = 1 | (MapVirtualKeyA(VK_F9, MAPVK_VK_TO_VSC) << 16);
        if (!PostMessageA(window.bar, WM_KEYDOWN, VK_F9, key) ||
            !PostMessageA(window.bar, WM_KEYUP, VK_F9, key | 0xc0000000)) return FALSE;
        fputs("PROBE stage=ide-f9\n", stderr);
        sent = TRUE;
        *stage = "ide-child";
    }
    return FALSE;
}
