package main

import "golang.org/x/sys/unix"

const (
	nativeArch = unix.AUDIT_ARCH_X86_64
	archName   = "x86_64"
	hasX32     = true
)

var syncCalls = []uint32{
	unix.SYS_FSYNC, unix.SYS_FDATASYNC, unix.SYS_SYNCFS,
	unix.SYS_SYNC, unix.SYS_SYNC_FILE_RANGE, unix.SYS_MSYNC,
}
