"""Unit tests of the strace line parser on fixed input. No process is traced."""

from accesslog.strace_backend import StraceParser, split_args, unescape


def parse(lines, cwd="/work"):
    parser = StraceParser("a1", cwd)
    out = []
    for line in lines:
        out.extend(parser.feed(line))
    return parser, [(r["pid"], r["comm"], r["op"], r["path"]) for r in out]


def test_open_and_read():
    _, got = parse([
        '10<cat> 100.000001 openat(AT_FDCWD</work>, "a.txt", O_RDONLY) = 3</work/a.txt>',
        '10<cat> 100.000002 read(3</work/a.txt>, ""..., 131072) = 6',
        '10<cat> 100.000003 read(3</work/a.txt>, "", 131072) = 0',
    ])
    assert got == [(10, "cat", "open", "/work/a.txt"), (10, "cat", "read", "/work/a.txt")]


def test_failed_calls_are_ignored():
    _, got = parse([
        '10<cat> 1.0 openat(AT_FDCWD</work>, "x", O_RDONLY) = -1 ENOENT (No such file or directory)',
        '10<cat> 1.1 newfstatat(AT_FDCWD</work>, "x", 0x7ffd, 0) = -1 ENOENT (No such file or directory)',
        '10<cat> 1.2 execve("/nope", [""...], 0x7ffd /* 3 vars */) = -1 ENOENT (No such file or directory)',
    ])
    assert got == []


def test_unfinished_and_resumed_calls_are_joined():
    parser, got = parse([
        '11<sh> 2.000001 openat(AT_FDCWD</work>, "b.txt", O_RDONLY <unfinished ...>',
        '12<wc> 2.000002 read(0<pipe:[77]>,  <unfinished ...>',
        '11<sh> 2.000003 <... openat resumed>) = 3</work/b.txt>',
        '12<wc> 2.000004 <... read resumed>""..., 16320) = 6',
    ])
    assert got == [(11, "sh", "open", "/work/b.txt")]
    assert parser.unparsed_lines == 0


def test_stat_family_and_relative_paths():
    _, got = parse([
        '10<x> 1.0 chdir("sub") = 0',
        '10<x> 1.1 stat("f", {st_mode=S_IFREG|0644, st_size=2, ...}) = 0',
        '10<x> 1.2 newfstatat(AT_FDCWD</work/sub>, "../g", {st_mode=S_IFREG|0644, ...}, 0) = 0',
        '10<x> 1.3 newfstatat(3</work/sub/f>, "", {st_mode=S_IFREG|0644, ...}, AT_EMPTY_PATH) = 0',
        '10<x> 1.4 statx(AT_FDCWD</work/sub>, "/abs/h", AT_STATX_SYNC_AS_STAT, STATX_ALL, {...}) = 0',
        '10<x> 1.5 access("f", R_OK) = 0',
    ])
    assert got == [
        (10, "x", "stat", "/work/sub/f"),
        (10, "x", "stat", "/work/g"),
        (10, "x", "stat", "/work/sub/f"),
        (10, "x", "stat", "/abs/h"),
        (10, "x", "stat", "/work/sub/f"),
    ]


def test_exec_uses_the_working_directory_of_the_child():
    _, got = parse([
        '10<sh> 1.0 chdir("/work/bin") = 0',
        '10<sh> 1.1 clone(child_stack=NULL, flags=CLONE_CHILD_CLEARTID|SIGCHLD, child_tidptr=0x7f) = 20<sh>',
        '20<tool> 1.2 execve("./tool", [""...], 0x55 /* 9 vars */) = 0',
    ])
    assert got == [(20, "tool", "exec", "/work/bin/tool")]


def test_threads_are_reported_under_the_process_id():
    _, got = parse([
        '10<py> 1.0 clone3({flags=CLONE_VM|CLONE_FS|CLONE_THREAD|CLONE_SIGHAND, ...}, 88) = 31<py>',
        '31<py> 1.1 openat(AT_FDCWD</work>, "t", O_RDONLY) = 5</work/t>',
    ])
    assert got == [(10, "py", "open", "/work/t")]


def test_mmap_sendfile_and_copy_file_range_count_as_reads():
    _, got = parse([
        '10<p> 1.0 mmap(NULL, 6, PROT_READ, MAP_SHARED, 3</work/m>, 0) = 0x7f0000000000',
        '10<p> 1.1 mmap(NULL, 8192, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0) = 0x7f0000001000',
        '10<p> 1.2 sendfile(1<pipe:[5]>, 3</work/s>, NULL, 4096) = 12',
        '10<p> 1.3 copy_file_range(3</work/c>, NULL, 4</out/c>, NULL, 9223372035781033984, 0) = 12',
        '10<p> 1.4 getdents64(3</work/dir>, 0x55 /* 4 entries */, 32768) = 104',
    ])
    assert got == [(10, "p", "read", "/work/m"), (10, "p", "read", "/work/s"),
                   (10, "p", "read", "/work/c"), (10, "p", "read", "/work/dir")]


def test_escapes_in_paths():
    assert unescape(r"a\"b\\c\n\303\251\x41") == 'a"b\\c\né' + "A"
    _, got = parse([
        r'10<c> 1.0 openat(AT_FDCWD</work>, "we\"ird, (name).txt", O_RDONLY) = 3</work/we"ird, (name).txt>',
        r'10<c> 1.1 stat("caf\303\251, x", {st_mode=S_IFREG|0644, ...}) = 0',
    ])
    assert got == [(10, "c", "open", '/work/we"ird, (name).txt'),
                   (10, "c", "stat", "/work/café, x")]


def test_split_args():
    args, tail = split_args('AT_FDCWD</w, x>, "a, b)", {st_mode=S_IFREG|0644, ...}, [1, 2]) = 0')
    assert args == ['AT_FDCWD</w, x>', '"a, b)"', '{st_mode=S_IFREG|0644, ...}', '[1, 2]']
    assert tail.strip() == "= 0"


def test_exit_and_signal_lines_produce_nothing():
    parser, got = parse([
        '10<cat> 1.0 +++ exited with 0 +++',
        '9<sh> 1.1 --- SIGCHLD {si_signo=SIGCHLD, si_code=CLD_EXITED, si_pid=10} ---',
        'garbage',
    ])
    assert got == []
    assert parser.unparsed_lines == 1


def test_command_name_is_tracked_across_vfork_and_execve():
    """Input copied in shape from strace 6.8, which kept printing the parent's
    name for a vfork child after its execve."""
    _, got = parse([
        '50<python3> 1.0 execve("/usr/bin/python3", [...], 0x7f /* 3 vars */) = 0',
        '51<python3> 1.1 execve("/usr/bin/cat", [...], 0x37 /* 3 vars */ <unfinished ...>',
        '50<python3> 1.2 <... vfork resumed>) = 51<cat>',
        '51<python3> 1.3 <... execve resumed>) = 0',
        '51<python3> 1.4 openat(AT_FDCWD</work>, "/work/a.txt", O_RDONLY) = 3</work/a.txt>',
        '50<python3> 1.5 openat(AT_FDCWD</work>, "/work/b.txt", O_RDONLY) = 3</work/b.txt>',
    ])
    assert got == [
        (50, "python3", "exec", "/usr/bin/python3"),
        (51, "cat", "exec", "/usr/bin/cat"),
        (51, "cat", "open", "/work/a.txt"),
        (50, "python3", "open", "/work/b.txt"),
    ]
