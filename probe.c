// Measure one fresh Templot process on a disposable CI desktop.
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
    int candidates, matches;
    BOOL details;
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
        s->candidates++;
        BOOL read = SendMessageTimeoutA(w, WM_GETTEXT, sizeof text, (LPARAM)text,
                                       SMTO_ABORTIFHUNG | SMTO_BLOCK, 100, NULL) != 0;
        compact(text);
        BOOL okLabel = !strcmp(text, "OK") || !strcmp(text, "&OK");
        int id = GetDlgCtrlID(w);
        if (s->details && s->candidates <= 10) {
            const char *label = !read ? "unreadable" : !*text ? "blank" :
                okLabel ? "OK" : !strcmp(text, s->view->caption) ? "expected" : "other";
            fprintf(stderr, "PROBE control=%s id=%d label=%s\n",
                    panel ? "panel" : "button", id, label);
        }
        if (!read || (!*s->view->caption && id == IDCANCEL)) return TRUE;
        // Templot 566d on Windows Server 2022 reports ID 0 for its single OK.
        BOOL nativeOK = !*s->view->caption && (id == 0 || id == IDOK) && okLabel;
        if (!strcmp(text, s->view->caption) || nativeOK) {
            s->button = w;
            s->matches++;
        }
    }
    return TRUE;
}

static BOOL press(const View *v, ULONGLONG deadline, BOOL details) {
    Search s = {.view = v, .deadline = deadline, .details = details};
    EnumChildWindows(v->dialog, controls, (LPARAM)&s);
    if (details)
        fprintf(stderr, "PROBE stage=%s candidates=%d matches=%d\n",
                v->stage, s.candidates, s.matches);
    // Never dismiss a multi-choice notice, even if one button is OK.
    if (!*v->caption && s.candidates != 1) return FALSE;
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
    ULONGLONG start = GetTickCount64(), deadline = start + 32000, stable = 0, nextLog = 0;
    HWND last = NULL, pad = NULL, observed = NULL;
    *stage = "startup";
    while (GetTickCount64() < deadline) {
        if (WaitForSingleObject(p->hProcess, 150) != WAIT_TIMEOUT) {
            DWORD code;
            if (GetExitCodeProcess(p->hProcess, &code))
                fprintf(stderr, "PROBE stage=early-exit exit_code=%lu\n", (unsigned long)code);
            *stage = "early-exit";
            return NULL;
        }
        View v = {.pid = p->dwProcessId};
        if (!EnumWindows(windows, (LPARAM)&v)) return NULL;
        if (ready(&v)) {
            if (v.pad != pad) {
                stable = GetTickCount64();
                pad = v.pad;
                fprintf(stderr, "PROBE stage=trackpad focus=active settling_ms=2000\n");
            }
            if (GetTickCount64() - stable >= 2000) return pad;
            continue;
        }
        pad = NULL;
        if (!v.dialog && v.panel && v.pad) {
            v.dialog = v.panel; v.stage = "panel"; v.caption = "&trackpad";
        }
        *stage = v.blocked ? "unexpected-dialog" : v.dialog ? v.stage :
                 v.pad ? "foreground" : "startup";
        ULONGLONG now = GetTickCount64();
        BOOL details = observed != v.dialog || now >= nextLog;
        if (details) {
            observed = v.dialog;
            nextLog = now + 5000;
            RECT r = {0};
            if (v.dialog) GetWindowRect(v.dialog, &r);
            fprintf(stderr, "PROBE elapsed_ms=%lu stage=%s size=%ldx%ld "
                    "trackpad=%d panel=%d focus=%d\n", (unsigned long)(now - start),
                    *stage, r.right - r.left, r.bottom - r.top, !!v.pad, !!v.panel,
                    owner(GetForegroundWindow()) == p->dwProcessId);
        }
        if (v.blocked) continue;
        if (v.dialog) {
            if (last == v.dialog) {
                if (details) fprintf(stderr, "PROBE action=waiting-for-close\n");
            } else if (press(&v, deadline, details)) {
                last = v.dialog;
                fprintf(stderr, "PROBE stage=%s action=click-posted\n", *stage);
            } else if (details) {
                fprintf(stderr, "PROBE action=no-click\n");
            }
        } else if (v.pad) {
            SetForegroundWindow(v.pad);
        }
    }
    fprintf(stderr, "PROBE timeout_ms=32000 stage=%s\n", *stage);
    return NULL;
}

static BOOL under_wine(void) {
    return GetProcAddress(GetModuleHandleA("ntdll.dll"), "wine_get_version") != NULL;
}

static ULONGLONG file_ticks(FILETIME time) {
    return ((ULONGLONG)time.dwHighDateTime << 32) + time.dwLowDateTime;
}

static BOOL cpu_ticks(HANDLE process, ULONGLONG *ticks) {
    FILETIME created, exited, kernel, user;
    if (!GetProcessTimes(process, &created, &exited, &kernel, &user)) return FALSE;
    *ticks = file_ticks(kernel) + file_ticks(user);
    return *ticks != 0 || under_wine();
}

// The instrumented Win64 build owns the mapping. Read aligned 64-bit totals
// only at sample boundaries. The extra field is main-thread time in 100 ns.
enum { TRACE_HEADER = 3, TRACE_FIELDS = 32, TRACE_VALUES = TRACE_FIELDS + 1 };
// WinEvent mapping. Fields 14 and 15 are last errors, 18 and 19 reserved.
enum { READER_HEADER = 5, READER_ERRORS = 14, READER_TIMINGS = 16,
       READER_USED = 18, READER_FIELDS = 20 };

static const volatile ULONGLONG *trace_open(DWORD pid, BOOL reader) {
    char name[64];
    snprintf(name, sizeof name, "Local\\Templot%s564_%lu",
             reader ? "WinEvent" : "Idle", (unsigned long)pid);
    HANDLE map = OpenFileMappingA(FILE_MAP_READ, FALSE, name);
    if (!map) return NULL;
    const ULONGLONG *view = MapViewOfFile(map, FILE_MAP_READ, 0, 0,
                    (reader ? READER_FIELDS : TRACE_FIELDS) * sizeof(ULONGLONG));
    CloseHandle(map);  // The view keeps the mapping alive.
    return view;
}

static BOOL trace_snapshot(const volatile ULONGLONG *view, HANDLE thread,
                           ULONGLONG values[TRACE_VALUES]) {
    for (int i = 0; i < TRACE_FIELDS; ++i) values[i] = view[i];
    LARGE_INTEGER frequency;
    if (values[0] != 564001 || values[1] > 1 || !QueryPerformanceFrequency(&frequency)
        || frequency.QuadPart <= 0 || values[2] != (ULONGLONG)frequency.QuadPart)
        return FALSE;
    values[TRACE_FIELDS] = 0;  // Unavailable on Wine.
    if (!under_wine()) {
        FILETIME created, exited, kernel, user;
        if (!GetThreadTimes(thread, &created, &exited, &kernel, &user)) return FALSE;
        values[TRACE_FIELDS] = file_ticks(kernel) + file_ticks(user);
    }
    return TRUE;
}

static BOOL trace_delta(const ULONGLONG first[TRACE_VALUES], ULONGLONG last[TRACE_VALUES]) {
    for (int i = 0; i < TRACE_HEADER; ++i)
        if (first[i] != last[i]) return FALSE;
    for (int i = TRACE_HEADER; i < TRACE_VALUES; ++i) {
        if (last[i] < first[i]) return FALSE;
        last[i] -= first[i];
    }
    return TRUE;
}

static LONGLONG reader_snapshot(const volatile ULONGLONG *view, HANDLE worker,
                                ULONGLONG values[READER_USED]) {
    for (int i = 0; i < READER_USED; ++i) values[i] = view[i];
    FILETIME created, exited, kernel, user;
    if (!worker || !GetThreadTimes(worker, &created, &exited, &kernel, &user)) return -1;
    return (LONGLONG)(file_ticks(kernel) + file_ticks(user));
}

static BOOL reader_delta(const ULONGLONG first[READER_USED], ULONGLONG last[READER_USED]) {
    for (int i = 0; i < READER_HEADER; ++i)
        if (first[i] != last[i]) return FALSE;
    for (int i = READER_HEADER; i < READER_USED; ++i) {
        if (i >= READER_ERRORS && i < READER_TIMINGS) {
            if (last[i] > MAXDWORD) return FALSE;
            continue;
        }
        if (last[i] < first[i]) return FALSE;
        last[i] -= first[i];
    }
    return TRUE;
}

#include "console_input.h"
#include "lazarus.h"

int main(int argc, char **argv) {
    if (argc < 4 || argc > 6) return 2;
    BOOL use_ide = !strcmp(argv[2], "ide") || !strcmp(argv[2], "debug");
    int required = use_ide ? 5 : 4;
    if (argc < required || argc > required + 1) return 2;
    const char *device = argc > required ? argv[required] : NULL;
    if (device && ((strcmp(argv[2], "ide") && strcmp(argv[2], "direct")) ||
                   (strcmp(device, "console") && strcmp(device, "nul")))) return 2;
    HWND console = NULL;
    HANDLE report_out = GetStdHandle(STD_OUTPUT_HANDLE);
    HANDLE report_err = GetStdHandle(STD_ERROR_HANDLE);
    PROCESS_INFORMATION ide = {0};
    char *end;
    long seconds = strtol(argv[3], &end, 10);
    if (*end || seconds < 1 || seconds > 30) return 2;
    DWORD flags;
    BOOL compare = use_ide || !strcmp(argv[2], "direct");
    BOOL reader = compare || !strcmp(argv[2], "reader");
    BOOL trace = reader || !strcmp(argv[2], "trace");
    if (!strcmp(argv[2], "console")) flags = CREATE_NEW_CONSOLE;
    else if (!strcmp(argv[2], "hidden")) flags = CREATE_NO_WINDOW;
    else if (!strcmp(argv[2], "detached")) flags = DETACHED_PROCESS;
    else if (!strcmp(argv[2], "standard") || trace) {
        // Start both variants like a graphical launcher, with no console to inherit.
        DWORD process;
        FreeConsole();
        if (GetConsoleProcessList(&process, 1)) {
            fprintf(stderr, "PROBE stage=launcher-console-still-attached\n");
            return 3;
        }
        flags = 0;
    }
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
    const volatile ULONGLONG *mapping = NULL;
    ULONGLONG before[TRACE_VALUES], after[TRACE_VALUES];
    const volatile ULONGLONG *reader_map = NULL;
    ULONGLONG reader_before[READER_USED], reader_after[READER_USED];
    HANDLE worker = NULL;
    DWORD tid = 0;
    LONGLONG worker_first = -1, worker_last = -1;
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
    if (device) {
        stage = "parent-console";
        if (!prepare_input(device, &si, &console, report_out, report_err)) {
            error = GetLastError();
            goto result;
        }
    }
    if (use_ide) {
        if (!launch_ide(argv[4], argv[1], &ide, &p, &stage, &si, console)) goto result;
    } else if (!CreateProcessA(argv[1], NULL, NULL, NULL, device || flags == DETACHED_PROCESS,
                               flags, NULL, NULL, &si, &p)) {
        error = GetLastError();
        goto result;
    }
    if (device) {
        CloseHandle(si.hStdInput);
        CloseHandle(si.hStdOutput);
    }
    if (!trace) CloseHandle(p.hThread);
    HWND pad = start_trackpad(&p, &stage);
    if (!pad) goto cleanup;
    if (use_ide) {
        stage = "ide-trackpad";
        DWORD pid = 0;
        p.dwThreadId = GetWindowThreadProcessId(pad, &pid);
        if (pid != p.dwProcessId || !p.dwThreadId) goto cleanup;
        p.hThread = OpenThread(THREAD_QUERY_INFORMATION, FALSE, p.dwThreadId);
        if (!p.hThread || GetProcessIdOfThread(p.hThread) != pid) goto cleanup;
    }
    if (compare) {
        stage = "debugger-check";
        BOOL debugged = FALSE;
        if (!CheckRemoteDebuggerPresent(p.hProcess, &debugged)) goto cleanup;
        fprintf(stderr, "PROBE stage=%s\n", debugged ? "debugger-present" : "debugger-absent");
        if (!!debugged != !strcmp(argv[2], "debug")) goto cleanup;
    }
    if (trace) {
        stage = "trace-map";
        mapping = trace_open(p.dwProcessId, FALSE);
        if (!mapping) goto cleanup;
    }
    if (reader) {
        stage = "reader-map";
        reader_map = trace_open(p.dwProcessId, TRUE);
        if (!reader_map || reader_map[0] != 564002) goto cleanup;
        ULONGLONG id = reader_map[1];
        if (!id || id > MAXDWORD || id == p.dwThreadId) goto cleanup;
        tid = (DWORD)id;
        worker = OpenThread(THREAD_QUERY_INFORMATION, FALSE, tid);
        if (worker) {
            DWORD pid = GetProcessIdOfThread(worker);
            if (pid && pid != p.dwProcessId) goto cleanup;
            if (!pid) {
                CloseHandle(worker);
                worker = NULL;
            }
        }
    }
    if (device) {
        stage = "parent-start";
        // The console build can minimise its console at GO. Hide it again for timing.
        if (IsWindowVisible(console)) {
            fputs("PROBE stage=hide-again\n", stderr);
            if (!hide_parent(console)) goto cleanup;
        }
        if (!console_snapshot(console, "start", ide.dwProcessId, p.dwProcessId)) goto cleanup;
    }
    stage = "clock";
    if (!cpu_ticks(p.hProcess, &first)) goto cleanup;
    if (trace) {
        stage = "trace-start";
        if (!trace_snapshot(mapping, p.hThread, before)) goto cleanup;
    }
    if (reader) {
        stage = "reader-start";
        worker_first = reader_snapshot(reader_map, worker, reader_before);
        if (reader_before[0] != 564002 || reader_before[1] != tid
            || reader_before[2] > 2 || reader_before[3] > MAXDWORD
            || reader_before[4] > 1) goto cleanup;
    }
    // The host measures Linux process ticks on Wine. GetProcessTimes can
    // report the caller's usage for another process on older Wine versions.
    fputs("MEASURE\n", stderr);
    fflush(stderr);
    begin = GetTickCount64();
    stage = "sample-exit";
    DWORD wait = WaitForSingleObject(p.hProcess, (DWORD)seconds * 1000);
    finish = GetTickCount64();
    BOOL snapshot_ok = !trace || trace_snapshot(mapping, p.hThread, after);
    if (reader) worker_last = reader_snapshot(reader_map, worker, reader_after);
    fputs("FINISHED\n", stderr);
    fflush(stderr);
    if (wait != WAIT_TIMEOUT) goto cleanup;
    if (trace) {
        stage = "trace-end";
        if (!snapshot_ok || !trace_delta(before, after)) goto cleanup;
    }
    if (reader) {
        stage = "reader-end";
        if (!reader_delta(reader_before, reader_after)) goto cleanup;
    }
    stage = "clock";
    if (finish <= begin || !cpu_ticks(p.hProcess, &last) || last < first)
        goto cleanup;
    if (device) {
        stage = "parent-end";
        if (!console_snapshot(console, "end", ide.dwProcessId, p.dwProcessId)) goto cleanup;
    }
    elapsed = (finish - begin) / 1000.0;
    stage = "foreground";
    View v = {.pid = p.dwProcessId};
    focused = EnumWindows(windows, (LPARAM)&v) && v.pad == pad && ready(&v);
    if (!focused) goto cleanup;
    snprintf(cpu, sizeof cpu, "%.7f", (last - first) / 10000000.0);
    stage = "trackpad";
    ok = TRUE;
cleanup:
    if (worker) CloseHandle(worker);
    if (reader_map) UnmapViewOfFile((const void *)reader_map);
    if (mapping) UnmapViewOfFile((const void *)mapping);
    if (trace && p.hThread) CloseHandle(p.hThread);
    if (elapsed > 0) Sleep(250); // Keep /proc available for the final tick count.
    if (WaitForSingleObject(p.hProcess, 0) == WAIT_TIMEOUT)
        TerminateProcess(p.hProcess, 0);
    if (WaitForSingleObject(p.hProcess, 2500) != WAIT_OBJECT_0) {
        stage = "cleanup"; ok = FALSE;
    }
    CloseHandle(p.hProcess);
result:
    if (ide.hProcess) {
        if (WaitForSingleObject(ide.hProcess, 0) == WAIT_TIMEOUT)
            TerminateProcess(ide.hProcess, 0);
        if (WaitForSingleObject(ide.hProcess, 2500) != WAIT_OBJECT_0) {
            stage = "ide-cleanup"; ok = FALSE;
        }
        CloseHandle(ide.hProcess);
    }
    if (sink != INVALID_HANDLE_VALUE) CloseHandle(sink);
    if (ok && trace) {
        fputs("TRACE", stderr);
        for (int i = 0; i < TRACE_VALUES; ++i)
            fprintf(stderr, " %llu", (unsigned long long)after[i]);
        fputc('\n', stderr);
        fflush(stderr);
    }
    if (ok && reader) {
        LONGLONG ticks = -1;
        if (worker_first >= 0 && worker_last >= worker_first)
            ticks = worker_last - worker_first;
        else
            fputs("PROBE worker_cpu=unavailable\n", stderr);
        fputs("READER", stderr);
        for (int i = 0; i < READER_USED; ++i)
            fprintf(stderr, " %llu", (unsigned long long)reader_after[i]);
        fprintf(stderr, " %lld\n", (long long)ticks);
        fflush(stderr);
    }
    printf("{\"status\":\"%s\",\"mode\":\"%s\",\"pid\":%lu,\"seconds\":%.3f,"
           "\"cpu_seconds\":%s,\"logical_cpus\":%lu,\"foreground\":%s,"
           "\"stage\":\"%s\",\"error\":%lu}\n",
           ok ? "ok" : "inconclusive", argv[2], (unsigned long)p.dwProcessId,
           elapsed, ok ? cpu : "null", (unsigned long)info.dwNumberOfProcessors,
           focused ? "true" : "false", stage, (unsigned long)error);
    return 0;
}
