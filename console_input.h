// The probe owns this console. Passing a handle and joining a console are
// separate observations. A GUI process may be absent from the process list.
static BOOL hidden_parent(HWND console) {
    return console && IsWindow(console) && GetConsoleWindow() == console
        && !IsWindowVisible(console);
}

static BOOL hide_parent(HWND console) {
    if (!console) return FALSE;
    for (int i = 0; i < 20; ++i) {
        if (hidden_parent(console)) return TRUE;
        if (!IsWindow(console) || GetConsoleWindow() != console) return FALSE;
        ShowWindow(console, SW_HIDE);
        Sleep(50);
    }
    return hidden_parent(console);
}

static BOOL prepare_input(const char *device, STARTUPINFOA *si, HWND *console,
                          HANDLE out, HANDLE err) {
    // Keep the probe's reporting pipes private across AllocConsole and launch.
    if (!SetHandleInformation(out, HANDLE_FLAG_INHERIT, 0) ||
        !SetHandleInformation(err, HANDLE_FLAG_INHERIT, 0) || !AllocConsole()) return FALSE;
    if (!SetStdHandle(STD_OUTPUT_HANDLE, out) || !SetStdHandle(STD_ERROR_HANDLE, err))
        return FALSE;
    *console = GetConsoleWindow();
    if (!hide_parent(*console)) return FALSE;
    fputs("PROBE stage=console-hidden\n", stderr);

    SECURITY_ATTRIBUTES attrs = {sizeof attrs, NULL, TRUE};
    DWORD access = GENERIC_READ | GENERIC_WRITE, share = FILE_SHARE_READ | FILE_SHARE_WRITE;
    HANDLE input = CreateFileA("CONIN$", access, share, &attrs, OPEN_EXISTING, 0, NULL);
    HANDLE output = CreateFileA("CONOUT$", access, share, &attrs, OPEN_EXISTING, 0, NULL);
    DWORD mode, flags;
    if (!GetConsoleMode(input, &mode) || !GetConsoleMode(output, &mode)) return FALSE;
    if (!strcmp(device, "nul")) {
        CloseHandle(input);
        input = CreateFileA("NUL", access, share, &attrs, OPEN_EXISTING, 0, NULL);
        if (input == INVALID_HANDLE_VALUE || GetConsoleMode(input, &mode)) return FALSE;
    }
    if (!GetHandleInformation(input, &flags) || !(flags & HANDLE_FLAG_INHERIT) ||
        !GetHandleInformation(output, &flags) || !(flags & HANDLE_FLAG_INHERIT)) return FALSE;
    si->dwFlags = STARTF_USESTDHANDLES;
    si->hStdInput = input;
    si->hStdOutput = si->hStdError = output;
    fprintf(stderr, "PROBE stage=input-%s\n", device);
    return TRUE;
}

static int membership(const DWORD *list, DWORD count, DWORD pid) {
    if (!pid || !count || count > 64) return -1;
    for (DWORD i = 0; i < count; ++i)
        if (list[i] == pid) return 1;
    return 0;
}

static BOOL console_snapshot(HWND console, const char *edge, DWORD ide, DWORD target) {
    DWORD list[64];
    DWORD count = GetConsoleProcessList(list, 64);
    if (membership(list, count, GetCurrentProcessId()) != 1) count = 0;
    BOOL hidden = hidden_parent(console);
    fprintf(stderr, "PARENT %s %d %d %d\n", edge, !!hidden,
            membership(list, count, ide), membership(list, count, target));
    return hidden;
}
