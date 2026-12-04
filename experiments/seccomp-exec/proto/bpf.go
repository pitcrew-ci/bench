package main

import "golang.org/x/sys/unix"

// The offsets of the fields in struct seccomp_data.
const (
	offNr   = 0
	offArch = 4
)

// x32Bit marks a call number of the x32 ABI on amd64.
const x32Bit = 0x40000000

// buildProgram returns the classic BPF program of the filter. A call of the native
// architecture with a number in nrs returns 0 with no work (SECCOMP_RET_ERRNO, errno 0).
// All other calls are allowed. When x32 is true, a number of the x32 ABI is allowed.
func buildProgram(arch uint32, nrs []uint32, x32 bool) []unix.SockFilter {
	ld := func(off uint32) unix.SockFilter {
		return unix.SockFilter{Code: unix.BPF_LD | unix.BPF_W | unix.BPF_ABS, K: off}
	}
	var p []unix.SockFilter
	// 0: load the architecture. 1: other architecture, jump to allow (patched below).
	p = append(p, ld(offArch))
	p = append(p, unix.SockFilter{Code: unix.BPF_JMP | unix.BPF_JEQ | unix.BPF_K, K: arch})
	archJump := len(p) - 1
	p = append(p, ld(offNr))
	x32Jump := -1
	if x32 {
		p = append(p, unix.SockFilter{Code: unix.BPF_JMP | unix.BPF_JGE | unix.BPF_K, K: x32Bit})
		x32Jump = len(p) - 1
	}
	var nrJumps []int
	for _, nr := range nrs {
		p = append(p, unix.SockFilter{Code: unix.BPF_JMP | unix.BPF_JEQ | unix.BPF_K, K: nr})
		nrJumps = append(nrJumps, len(p)-1)
	}
	allow := len(p)
	p = append(p, unix.SockFilter{Code: unix.BPF_RET | unix.BPF_K, K: unix.SECCOMP_RET_ALLOW})
	errno0 := len(p)
	p = append(p, unix.SockFilter{Code: unix.BPF_RET | unix.BPF_K, K: unix.SECCOMP_RET_ERRNO | 0})
	// The architecture test: equal goes on, not equal goes to allow.
	p[archJump].Jt, p[archJump].Jf = 0, uint8(allow-archJump-1)
	if x32Jump >= 0 {
		// Greater or equal goes to allow, else goes on.
		p[x32Jump].Jt, p[x32Jump].Jf = uint8(allow-x32Jump-1), 0
	}
	for _, j := range nrJumps {
		p[j].Jt, p[j].Jf = uint8(errno0-j-1), 0
	}
	return p
}
