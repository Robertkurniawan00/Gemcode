/*
 * Native Workspace Fast Searcher in C (Cross-Platform Windows UTF-16 & POSIX dirent.h)
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

#ifdef _WIN32
#include <windows.h>
#else
#include <dirent.h>
#include <sys/stat.h>
#endif

#define MAX_PATH_SAFE 8192
#define MAX_LINE_SAFE 16384

static int match_count = 0;
static const int MAX_MATCHES = 300;

static int is_ignored_name(const char* name) {
    return (
        strcmp(name, ".") == 0 ||
        strcmp(name, "..") == 0 ||
        strcmp(name, ".git") == 0 ||
        strcmp(name, "node_modules") == 0 ||
        strcmp(name, "__pycache__") == 0 ||
        strcmp(name, ".gemini") == 0 ||
        strcmp(name, "bin") == 0 ||
        strcmp(name, "dist") == 0 ||
        strcmp(name, "build") == 0 ||
        strcmp(name, "vendor") == 0 ||
        strcmp(name, "sessions") == 0 ||
        strcmp(name, "venv") == 0 ||
        strcmp(name, ".venv") == 0 ||
        strcmp(name, "_backup_unlock_tool") == 0
    );
}

static int ends_with_ci(const char* str, const char* suffix) {
    size_t slen = strlen(str);
    size_t xlen = strlen(suffix);
    if (slen < xlen) return 0;
    for (size_t i = 0; i < xlen; i++) {
        if (tolower((unsigned char)str[slen - xlen + i]) != tolower((unsigned char)suffix[i])) {
            return 0;
        }
    }
    return 1;
}

static int is_skippable_asset(const char* name) {
    return ends_with_ci(name, ".min.js") || ends_with_ci(name, ".min.css") || ends_with_ci(name, ".map") || ends_with_ci(name, ".exe") || ends_with_ci(name, ".dll");
}

const char* stristr(const char* haystack, const char* needle) {
    if (!haystack || !needle) return NULL;
    size_t needle_len = strlen(needle);
    if (needle_len == 0) return haystack;

    for (; *haystack; haystack++) {
        size_t i;
        for (i = 0; i < needle_len; i++) {
            if (!haystack[i]) return NULL;
            if (tolower((unsigned char)haystack[i]) != tolower((unsigned char)needle[i])) {
                break;
            }
        }
        if (i == needle_len) return haystack;
    }
    return NULL;
}

static int is_binary_file(FILE* f) {
    char sample[1024];
    size_t n = fread(sample, 1, sizeof(sample), f);
    rewind(f);
    for (size_t i = 0; i < n; i++) {
        if (sample[i] == '\0') {
            return 1;
        }
    }
    return 0;
}

static FILE* open_utf8_read(const char* utf8_path) {
#ifdef _WIN32
    wchar_t wpath[MAX_PATH_SAFE];
    if (MultiByteToWideChar(CP_UTF8, 0, utf8_path, -1, wpath, MAX_PATH_SAFE) > 0) {
        return _wfopen(wpath, L"rb");
    }
#endif
    return fopen(utf8_path, "rb");
}

void search_file(const char* filepath, const char* query) {
    FILE* f = open_utf8_read(filepath);
    if (!f) return;

    if (is_binary_file(f)) {
        fclose(f);
        return;
    }

    char line[MAX_LINE_SAFE];
    int line_num = 1;
    int matched_this_line = 0;

    while (fgets(line, sizeof(line), f)) {
        size_t len = strlen(line);
        int has_eol = (len > 0 && line[len - 1] == '\n');
        if (!matched_this_line && stristr(line, query)) {
            while (len > 0 && (line[len - 1] == '\n' || line[len - 1] == '\r')) {
                line[--len] = '\0';
            }
            printf("%s:%d:%s\n", filepath, line_num, line);
            matched_this_line = 1;
            match_count++;
            if (match_count >= MAX_MATCHES) {
                fclose(f);
                return;
            }
        }
        if (has_eol) {
            line_num++;
            matched_this_line = 0;
        }
    }
    fclose(f);
}

void walk_directory(const char* base_dir, const char* query) {
    if (match_count >= MAX_MATCHES) return;

#ifdef _WIN32
    char search_utf8[MAX_PATH_SAFE];
    int sn = snprintf(search_utf8, sizeof(search_utf8), "%s\\*", base_dir);
    if (sn < 0 || (size_t)sn >= sizeof(search_utf8)) return;

    wchar_t wsearch[MAX_PATH_SAFE];
    if (MultiByteToWideChar(CP_UTF8, 0, search_utf8, -1, wsearch, MAX_PATH_SAFE) <= 0) return;

    WIN32_FIND_DATAW fd;
    HANDLE hFind = FindFirstFileW(wsearch, &fd);
    if (hFind == INVALID_HANDLE_VALUE) return;

    do {
        char entry_utf8[MAX_PATH_SAFE];
        if (WideCharToMultiByte(CP_UTF8, 0, fd.cFileName, -1, entry_utf8, sizeof(entry_utf8), NULL, NULL) <= 0) continue;
        if (is_ignored_name(entry_utf8)) continue;

        char full_path[MAX_PATH_SAFE];
        sn = snprintf(full_path, sizeof(full_path), "%s\\%s", base_dir, entry_utf8);
        if (sn < 0 || (size_t)sn >= sizeof(full_path)) continue;

        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            walk_directory(full_path, query);
        } else if (!is_skippable_asset(entry_utf8)) {
            search_file(full_path, query);
        }
    } while (FindNextFileW(hFind, &fd) && match_count < MAX_MATCHES);

    FindClose(hFind);
#else
    DIR* dir = opendir(base_dir);
    if (!dir) return;
    struct dirent* ent;
    while ((ent = readdir(dir)) != NULL && match_count < MAX_MATCHES) {
        if (is_ignored_name(ent->d_name)) continue;
        char full_path[MAX_PATH_SAFE];
        int sn = snprintf(full_path, sizeof(full_path), "%s/%s", base_dir, ent->d_name);
        if (sn < 0 || (size_t)sn >= sizeof(full_path)) continue;

        struct stat st;
        if (stat(full_path, &st) != 0) continue;
        if (S_ISDIR(st.st_mode)) {
            walk_directory(full_path, query);
        } else if (S_ISREG(st.st_mode) && !is_skippable_asset(ent->d_name)) {
            search_file(full_path, query);
        }
    }
    closedir(dir);
#endif
}

int main(int argc, char* argv[]) {
#ifdef _WIN32
    SetConsoleOutputCP(CP_UTF8);
#endif
    if (argc < 3) {
        fprintf(stderr, "Usage: fast_search <directory> <query>\n");
        return 1;
    }
    walk_directory(argv[1], argv[2]);
    return 0;
}
