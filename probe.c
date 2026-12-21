// Measure one fresh Templot 566d process on a disposable CI desktop.
#define _WIN32_WINNT 0x0601
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    DWORD pid;
    HWND pad, panel, dialog;
    const char *stage, *caption;
    BOOL blocked;
} View;

static DWORD owner(HWND w) {
    DWORD pid = 0;
    GetWindowThreadProcessId(w, &pid);
    return pid;
}

// Templot pads some Win32 captions with spaces for display.
static void compact(char *s) {
    char *out = s;
    BOOL space = FALSE;
    for (const char *p = s; *p; p++) {
        if (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') {
            space = out != s;
        } else {
            if (space) *out++ = ' ';
            *out++ = *p;
            space = FALSE;
        }
    }
    *out = 0;
}

static BOOL CALLBACK windows(HWND w, LPARAM param) {
    View *v = (View *)param;
    RECT r;
    char title[256] = "";
    if (owner(w) != v->pid || !IsWindowVisible(w) || !IsWindowEnabled(w)
        || !GetWindowRect(w, &r) || IsRectEmpty(&r)) return TRUE;
    GetWindowTextA(w, title, sizeof title);
    compact(title);
    if (strstr(title, "trackpad :") && strstr(title, "no mouse actions active")) {
        if (!IsIconic(w)) v->pad = w;
    } else if (!strcmp(title, "TEMPLOT5 program panel")) {
        v->panel = w;
    } else if (!strcmp(title, "welcome to TEMPLOT")) {
        v->dialog = w; v->stage = "welcome"; v->caption = "GO";
    } else if (!strcmp(title, "Templot5")) {
        // The session backup and offline update notices use one owner-drawn OK.
        v->dialog = w; v->stage = "notice"; v->caption = "";
    } else if (!strcmp(title, "no printer")) {
        v->dialog = w; v->stage = "printer"; v->caption = "O K";
    } else if (!strcmp(title, "Running on Linux / Wine / CrossOver")) {
        v->dialog = w; v->stage = "wine"; v->caption = "OK";
    } else if (GetWindowLongPtr(w, GWL_EXSTYLE) & WS_EX_DLGMODALFRAME) {
        v->blocked = TRUE;
    }
    return TRUE;
}

typedef struct {
    const View *view;
    HWND button;
    int matches;
    ULONGLONG deadline;
} Search;

static BOOL CALLBACK controls(HWND w, LPARAM param) {
    Search *s = (Search *)param;
    char text[128] = "", kind[64] = "";
    if (GetTickCount64() >= s->deadline) return FALSE;
    if (owner(w) != s->view->pid || !IsWindowVisible(w) || !IsWindowEnabled(w))
        return TRUE;
    GetClassNameA(w, kind, sizeof kind);
    BOOL panel = !strcmp(kind, "Window") &&
        (!strcmp(s->view->caption, "O K") || !strcmp(s->view->caption, "OK"));
    if (!strcmp(kind, "Button") || panel) {
        if (!SendMessageTimeoutA(w, WM_GETTEXT, sizeof text, (LPARAM)text,
                                SMTO_ABORTIFHUNG | SMTO_BLOCK, 100, NULL)) {
            if (!*s->view->caption) { s->matches = -1; return FALSE; }
            return TRUE;
        }
        compact(text);
        if (!strcmp(text, s->view->caption)) {
            s->button = w;
            s->matches++;
        } else if (!*s->view->caption) {
            // Never dismiss a multi-choice notice.
            s->matches = -1;
            return FALSE;
        }
    }
    return TRUE;
}

static BOOL press(const View *v, ULONGLONG deadline) {
    Search s = {v, NULL, 0, deadline};
    EnumChildWindows(v->dialog, controls, (LPARAM)&s);
    if (s.matches != 1 || owner(s.button) != v->pid
        || !IsChild(v->dialog, s.button) || GetTickCount64() >= deadline)
        return FALSE;
    SetForegroundWindow(v->dialog);
    char kind[64] = "";
    GetClassNameA(s.button, kind, sizeof kind);
    if (!strcmp(kind, "Button"))
        return PostMessageA(s.button, BM_CLICK, 0, 0);
    // Printer and Wine alerts use a Lazarus panel for OK.
    RECT r;
    if (!GetClientRect(s.button, &r)) return FALSE;
    LPARAM pt = MAKELPARAM(r.right / 2, r.bottom / 2);
    return PostMessageA(s.button, WM_LBUTTONDOWN, MK_LBUTTON, pt)
        && PostMessageA(s.button, WM_LBUTTONUP, 0, pt);
}

static BOOL ready(const View *v) {
    return v->pad && !v->dialog && !v->blocked && GetForegroundWindow() == v->pad;
}

static HWND start_trackpad(PROCESS_INFORMATION *p, const char **stage) {
    ULONGLONG deadline = GetTickCount64() + 32000, stable = 0;
    HWND last = NULL, pad = NULL;
    *stage = "startup";
    while (GetTickCount64() < deadline) {
        if (WaitForSingleObject(p->hProcess, 150) != WAIT_TIMEOUT) {
            *stage = "early-exit";
            return NULL;
        }
        View v = {.pid = p->dwProcessId};
        if (!EnumWindows(windows, (LPARAM)&v)) return NULL;
        if (ready(&v)) {
            if (v.pad != pad) {
                stable = GetTickCount64();
                pad = v.pad;
            }
            if (GetTickCount64() - stable >= 2000) return pad;
            continue;
        }
        pad = NULL;
        if (v.blocked) { *stage = "unexpected-dialog"; continue; }
        if (!v.dialog && v.panel && v.pad) {
            v.dialog = v.panel; v.stage = "panel"; v.caption = "&trackpad";
        }
        if (v.dialog) {
            *stage = v.stage;
            if (last != v.dialog && press(&v, deadline)) last = v.dialog;
        } else if (v.pad) {
            *stage = "foreground";
            SetForegroundWindow(v.pad);
        }
    }
    return NULL;
}

static BOOL cpu_ticks(HANDLE process, ULONGLONG *ticks) {
    FILETIME created, exited, kernel, user;
    if (!GetProcessTimes(process, &created, &exited, &kernel, &user)) return FALSE;
    *ticks = ((ULONGLONG)kernel.dwHighDateTime << 32) + kernel.dwLowDateTime
           + ((ULONGLONG)user.dwHighDateTime << 32) + user.dwLowDateTime;
    return *ticks != 0 || GetProcAddress(GetModuleHandleA("ntdll.dll"),
                                        "wine_get_version") != NULL;
}

int main(int argc, char **argv) {
    if (argc != 4) return 2;
    char *end;
    long seconds = strtol(argv[3], &end, 10);
    if (*end || seconds < 1 || seconds > 30) return 2;
    DWORD flags;
    if (!strcmp(argv[2], "console")) flags = CREATE_NEW_CONSOLE;
    else if (!strcmp(argv[2], "hidden")) flags = CREATE_NO_WINDOW;
    else if (!strcmp(argv[2], "detached")) flags = DETACHED_PROCESS;
    else return 2;

    SYSTEM_INFO info;
    GetSystemInfo(&info);
    STARTUPINFOA si = {.cb = sizeof si};
    PROCESS_INFORMATION p = {0};
    HANDLE sink = INVALID_HANDLE_VALUE;
    const char *stage = "launch";
    BOOL ok = FALSE, focused = FALSE;
    DWORD error = 0;
    ULONGLONG first, last, begin, finish;
    double elapsed = 0;
    char cpu[48] = "null";
    if (flags == DETACHED_PROCESS) {
        SECURITY_ATTRIBUTES attrs = {sizeof attrs, NULL, TRUE};
        sink = CreateFileA("NUL", GENERIC_READ | GENERIC_WRITE,
                           FILE_SHARE_READ | FILE_SHARE_WRITE, &attrs,
                           OPEN_EXISTING, 0, NULL);
        if (sink == INVALID_HANDLE_VALUE) { error = GetLastError(); goto result; }
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdInput = si.hStdOutput = si.hStdError = sink;
    }
    if (!CreateProcessA(argv[1], NULL, NULL, NULL, flags == DETACHED_PROCESS,
                        flags, NULL, NULL, &si, &p)) {
        error = GetLastError();
        goto result;
    }
    CloseHandle(p.hThread);
    HWND pad = start_trackpad(&p, &stage);
    if (!pad) goto cleanup;
    stage = "clock";
    if (!cpu_ticks(p.hProcess, &first)) goto cleanup;
    // The host measures Linux process ticks on Wine. GetProcessTimes can
    // report the caller's usage for another process on older Wine versions.
    fputs("MEASURE\n", stderr);
    fflush(stderr);
    begin = GetTickCount64();
    stage = "sample-exit";
    DWORD wait = WaitForSingleObject(p.hProcess, (DWORD)seconds * 1000);
    finish = GetTickCount64();
    fputs("FINISHED\n", stderr);
    fflush(stderr);
    if (wait != WAIT_TIMEOUT) goto cleanup;
    stage = "clock";
    if (finish <= begin || !cpu_ticks(p.hProcess, &last) || last < first)
        goto cleanup;
    elapsed = (finish - begin) / 1000.0;
    stage = "foreground";
    View v = {.pid = p.dwProcessId};
    focused = EnumWindows(windows, (LPARAM)&v) && v.pad == pad && ready(&v);
    if (!focused) goto cleanup;
    snprintf(cpu, sizeof cpu, "%.7f", (last - first) / 10000000.0);
    stage = "trackpad";
    ok = TRUE;
cleanup:
    if (elapsed > 0) Sleep(250); // Keep /proc available for the final tick count.
    if (WaitForSingleObject(p.hProcess, 0) == WAIT_TIMEOUT)
        TerminateProcess(p.hProcess, 0);
    if (WaitForSingleObject(p.hProcess, 2500) != WAIT_OBJECT_0) {
        stage = "cleanup"; ok = FALSE;
    }
    CloseHandle(p.hProcess);
result:
    if (sink != INVALID_HANDLE_VALUE) CloseHandle(sink);
    printf("{\"status\":\"%s\",\"mode\":\"%s\",\"pid\":%lu,\"seconds\":%.3f,"
           "\"cpu_seconds\":%s,\"logical_cpus\":%lu,\"foreground\":%s,"
           "\"stage\":\"%s\",\"error\":%lu}\n",
           ok ? "ok" : "inconclusive", argv[2], (unsigned long)p.dwProcessId,
           elapsed, ok ? cpu : "null", (unsigned long)info.dwNumberOfProcessors,
           focused ? "true" : "false", stage, (unsigned long)error);
    return 0;
}
