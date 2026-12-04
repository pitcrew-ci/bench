// Command seccompexec installs a seccomp filter and then runs a command.
// The filter makes fsync, fdatasync, syncfs, sync, sync_file_range and msync return 0 with
// no work. All other calls are as before. Each child keeps the filter after execve.
//
// Usage: seccompexec [--root] [--no-spec-allow] -- COMMAND [ARG ...]
//
//	--root           do not set no_new_privs; the filter needs the capability CAP_SYS_ADMIN
//	--no-spec-allow  do not ask for SECCOMP_FILTER_FLAG_SPEC_ALLOW
//
// The record of the install goes to stderr in one line that starts with "seccompexec:".
// This is a bench prototype. It is not a security sandbox.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"runtime"
	"syscall"
	"unsafe"

	"golang.org/x/sys/unix"
)

func install(prog []unix.SockFilter, flags uintptr) (syscall.Errno, uintptr) {
	fp := unix.SockFprog{Len: uint16(len(prog)), Filter: &prog[0]}
	r, _, e := syscall.Syscall(unix.SYS_SECCOMP, unix.SECCOMP_SET_MODE_FILTER, flags, uintptr(unsafe.Pointer(&fp)))
	runtime.KeepAlive(prog)
	return e, r
}

// load tries the steps of the design: TSYNC with SPEC_ALLOW, then without SPEC_ALLOW on
// EINVAL, then no_new_privs on EACCES. It returns the mode and the SPEC_ALLOW state.
func load(prog []unix.SockFilter, rootOnly, specAllow bool) (mode, spec string, err error) {
	mode = "root"
	flags := uintptr(unix.SECCOMP_FILTER_FLAG_TSYNC)
	spec = "no"
	if specAllow {
		flags |= unix.SECCOMP_FILTER_FLAG_SPEC_ALLOW
		spec = "yes"
	}
	nnp := false
	for attempt := 0; attempt < 4; attempt++ {
		e, r := install(prog, flags)
		switch {
		case e == 0 && r == 0:
			// The flag can be set before the start. Read the state, not the path taken.
			if v, err := unix.PrctlRetInt(unix.PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0); err == nil && v == 1 {
				mode = "no_new_privs"
			}
			return mode, spec, nil
		case e == 0:
			return "", "", fmt.Errorf("thread %d did not synchronize", r)
		case e == syscall.EINVAL && flags&unix.SECCOMP_FILTER_FLAG_SPEC_ALLOW != 0:
			flags &^= unix.SECCOMP_FILTER_FLAG_SPEC_ALLOW
			spec = "refused"
		case e == syscall.EACCES && !nnp && !rootOnly:
			if err := unix.Prctl(unix.PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0); err != nil {
				return "", "", fmt.Errorf("prctl no_new_privs: %w", err)
			}
			nnp = true
			mode = "no_new_privs"
		default:
			return "", "", e
		}
	}
	return "", "", fmt.Errorf("too many attempts")
}

func main() {
	args := os.Args[1:]
	rootOnly, specAllow := false, true
	for len(args) > 0 && args[0] != "--" {
		switch args[0] {
		case "--root":
			rootOnly = true
		case "--no-spec-allow":
			specAllow = false
		default:
			fmt.Fprintln(os.Stderr, "seccompexec: unknown option", args[0])
			os.Exit(2)
		}
		args = args[1:]
	}
	if len(args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: seccompexec [--root] [--no-spec-allow] -- COMMAND [ARG ...]")
		os.Exit(2)
	}
	args = args[1:]
	path, err := exec.LookPath(args[0])
	if err != nil {
		fmt.Fprintln(os.Stderr, "seccompexec:", err)
		os.Exit(127)
	}
	// The filter is per thread. The exec must run on the thread that installs it.
	runtime.LockOSThread()
	prog := buildProgram(nativeArch, syncCalls, hasX32)
	mode, spec, err := load(prog, rootOnly, specAllow)
	if err != nil {
		fmt.Fprintf(os.Stderr, "seccompexec: skipped: the kernel refused the filter: %v\n", err)
		os.Exit(126)
	}
	// Probe: fsync(-1) must return 0.
	if e := syscall.Fsync(-1); e != nil {
		fmt.Fprintf(os.Stderr, "seccompexec: failed: the filter is installed, but fsync(-1) returns %v\n", e)
		os.Exit(126)
	}
	fmt.Fprintf(os.Stderr, "seccompexec: applied: seccomp filter, %s, %s, spec_allow=%s\n", archName, mode, spec)
	if err := syscall.Exec(path, args, os.Environ()); err != nil {
		fmt.Fprintln(os.Stderr, "seccompexec:", err)
		os.Exit(126)
	}
}
