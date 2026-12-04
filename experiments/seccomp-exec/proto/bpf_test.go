package main

import (
	"testing"

	"golang.org/x/sys/unix"
)

// run is a small interpreter for the instructions that buildProgram emits.
func run(prog []unix.SockFilter, arch, nr uint32) uint32 {
	var acc uint32
	for pc := 0; pc < len(prog); pc++ {
		in := prog[pc]
		switch in.Code {
		case unix.BPF_LD | unix.BPF_W | unix.BPF_ABS:
			if in.K == offArch {
				acc = arch
			} else {
				acc = nr
			}
		case unix.BPF_JMP | unix.BPF_JEQ | unix.BPF_K:
			if acc == in.K {
				pc += int(in.Jt)
			} else {
				pc += int(in.Jf)
			}
		case unix.BPF_JMP | unix.BPF_JGE | unix.BPF_K:
			if acc >= in.K {
				pc += int(in.Jt)
			} else {
				pc += int(in.Jf)
			}
		case unix.BPF_RET | unix.BPF_K:
			return in.K
		default:
			panic("unknown instruction")
		}
	}
	panic("no return")
}

func TestProgram(t *testing.T) {
	prog := buildProgram(nativeArch, syncCalls, hasX32)
	if len(syncCalls) != 6 {
		t.Fatalf("want 6 calls, have %d", len(syncCalls))
	}
	for _, nr := range syncCalls {
		if got := run(prog, nativeArch, nr); got != unix.SECCOMP_RET_ERRNO {
			t.Errorf("call %d: got %#x, want errno 0", nr, got)
		}
	}
	for _, nr := range []uint32{0, 1, unix.SYS_WRITE, unix.SYS_EXECVE, 400} {
		if got := run(prog, nativeArch, nr); got != unix.SECCOMP_RET_ALLOW {
			t.Errorf("call %d: got %#x, want allow", nr, got)
		}
	}
	// Another architecture passes with no change, also with a sync call number.
	if got := run(prog, 0x40000003, syncCalls[0]); got != unix.SECCOMP_RET_ALLOW {
		t.Errorf("foreign architecture: got %#x, want allow", got)
	}
	if hasX32 {
		if got := run(prog, nativeArch, x32Bit|syncCalls[0]); got != unix.SECCOMP_RET_ALLOW {
			t.Errorf("x32 number: got %#x, want allow", got)
		}
	}
}
