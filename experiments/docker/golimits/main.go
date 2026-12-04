// Command golimits writes n blocks of 4 KiB with one durability method and
// prints the time. It shows which methods a seccomp no-sync filter changes.
//
// Usage: golimits <mode> <n> <dir>
//
// Modes:
//
//	fsync, fdatasync, sync_file_range, syncfs   write, then the system call
//	osync, odsync                               open with O_SYNC or O_DSYNC
//	rwf_dsync, rwf_sync                         pwritev2 with RWF_DSYNC or RWF_SYNC
//	odirect                                     open with O_DIRECT (no sync call)
//	msync                                       mmap, write a page, msync(MS_SYNC)
//	iouring_fsync                               write, then IORING_OP_FSYNC
//	buffered                                    write only (reference)
//
// Output: "ms=<n>" on success, or "ms=-1 err=<text>" when the method fails.
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strconv"
	"syscall"
	"time"
	"unsafe"
)

const blk = 4096

func main() {
	if len(os.Args) != 4 {
		fmt.Fprintln(os.Stderr, "usage: golimits <mode> <n> <dir>")
		os.Exit(2)
	}
	n, err := strconv.Atoi(os.Args[2])
	if err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(2)
	}
	path := filepath.Join(os.Args[3], "golimits.dat")
	defer os.Remove(path)
	start := time.Now()
	if err := run(os.Args[1], n, path); err != nil {
		fmt.Printf("ms=-1 err=%s\n", sanitize(err.Error()))
		return
	}
	fmt.Printf("ms=%d\n", time.Since(start).Milliseconds())
}

func sanitize(s string) string {
	b := []byte(s)
	for i, c := range b {
		if c == ' ' {
			b[i] = '_'
		}
	}
	return string(b)
}

// alignedBuf returns a page-aligned block (O_DIRECT needs it).
func alignedBuf() ([]byte, error) {
	b, err := syscall.Mmap(-1, 0, blk, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_ANON|syscall.MAP_PRIVATE)
	if err != nil {
		return nil, err
	}
	for i := range b {
		b[i] = byte(i)
	}
	return b, nil
}

func open(path string, extra int) (int, error) {
	return syscall.Open(path, syscall.O_CREAT|syscall.O_WRONLY|syscall.O_TRUNC|syscall.O_CLOEXEC|extra, 0o644)
}

func writeAll(fd int, buf []byte) error {
	w, err := syscall.Write(fd, buf)
	if err != nil {
		return fmt.Errorf("write: %v", err)
	}
	if w != len(buf) {
		return fmt.Errorf("short write %d", w)
	}
	return nil
}

func run(mode string, n int, path string) error {
	buf, err := alignedBuf()
	if err != nil {
		return err
	}
	switch mode {
	case "msync":
		return runMsync(n, path)
	case "rwf_dsync", "rwf_sync":
		flag := 0x2 // RWF_DSYNC
		if mode == "rwf_sync" {
			flag = 0x4 // RWF_SYNC
		}
		fd, err := open(path, 0)
		if err != nil {
			return err
		}
		defer syscall.Close(fd)
		iov := syscall.Iovec{Base: &buf[0]}
		iov.SetLen(blk)
		for i := 0; i < n; i++ {
			r, _, e := syscall.Syscall6(sysPwritev2, uintptr(fd), uintptr(unsafe.Pointer(&iov)), 1,
				uintptr(i*blk), 0, uintptr(flag))
			if e != 0 {
				return fmt.Errorf("pwritev2: %v", e)
			}
			if int(r) != blk {
				return fmt.Errorf("short pwritev2 %d", r)
			}
		}
		return nil
	}
	extra := 0
	switch mode {
	case "osync":
		extra = syscall.O_SYNC
	case "odsync":
		extra = syscall.O_DSYNC
	case "odirect":
		extra = syscall.O_DIRECT
	}
	fd, err := open(path, extra)
	if err != nil {
		return fmt.Errorf("open: %v", err)
	}
	defer syscall.Close(fd)
	var ring *ring
	if mode == "iouring_fsync" {
		if ring, err = newRing(); err != nil {
			return err
		}
	}
	for i := 0; i < n; i++ {
		if err := writeAll(fd, buf); err != nil {
			return err
		}
		var e error
		switch mode {
		case "fsync":
			e = syscall.Fsync(fd)
		case "fdatasync":
			e = syscall.Fdatasync(fd)
		case "sync_file_range":
			// SYNC_FILE_RANGE_WAIT_BEFORE | WRITE | WAIT_AFTER
			_, _, en := syscall.Syscall6(syscall.SYS_SYNC_FILE_RANGE, uintptr(fd), uintptr(i*blk), blk, 7, 0, 0)
			if en != 0 {
				e = en
			}
		case "syncfs":
			_, _, en := syscall.Syscall(sysSyncfs, uintptr(fd), 0, 0)
			if en != 0 {
				e = en
			}
		case "iouring_fsync":
			e = ring.fsync(fd)
		case "osync", "odsync", "odirect", "buffered":
		default:
			return fmt.Errorf("unknown mode %q", mode)
		}
		if e != nil {
			return fmt.Errorf("%s: %v", mode, e)
		}
	}
	return nil
}

func runMsync(n int, path string) error {
	fd, err := syscall.Open(path, syscall.O_CREAT|syscall.O_RDWR|syscall.O_TRUNC|syscall.O_CLOEXEC, 0o644)
	if err != nil {
		return err
	}
	defer syscall.Close(fd)
	if err := syscall.Ftruncate(fd, int64(n*blk)); err != nil {
		return err
	}
	m, err := syscall.Mmap(fd, 0, n*blk, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED)
	if err != nil {
		return err
	}
	defer syscall.Munmap(m)
	for i := 0; i < n; i++ {
		page := m[i*blk : (i+1)*blk]
		for j := range page {
			page[j] = byte(i + j)
		}
		_, _, e := syscall.Syscall(syscall.SYS_MSYNC, uintptr(unsafe.Pointer(&page[0])), blk, 4) // MS_SYNC
		if e != 0 {
			return fmt.Errorf("msync: %v", e)
		}
	}
	return nil
}
