package main

import (
	"fmt"
	"sync/atomic"
	"syscall"
	"unsafe"
)

// A minimal io_uring with one operation: IORING_OP_FSYNC.
// A seccomp filter sees io_uring_enter, not the operations in the ring.

const (
	sysIoUringSetup = 425
	sysIoUringEnter = 426
	opFsync         = 3
	enterGetEvents  = 1
	offSQRing       = 0
	offCQRing       = 0x8000000
	offSQEs         = 0x10000000
	sqeSize         = 64
	cqeSize         = 16
)

type sqOffsets struct {
	Head, Tail, RingMask, RingEntries, Flags, Dropped, Array, Resv1 uint32
	UserAddr                                                        uint64
}

type cqOffsets struct {
	Head, Tail, RingMask, RingEntries, Overflow, Cqes, Flags, Resv1 uint32
	UserAddr                                                        uint64
}

type params struct {
	SqEntries, CqEntries, Flags, SqThreadCPU, SqThreadIdle, Features, WqFd uint32
	Resv                                                                   [3]uint32
	SqOff                                                                  sqOffsets
	CqOff                                                                  cqOffsets
}

type ring struct {
	fd     int
	p      params
	sq, cq []byte
	sqes   []byte
}

func newRing() (*ring, error) {
	r := &ring{}
	fd, _, e := syscall.Syscall(sysIoUringSetup, 4, uintptr(unsafe.Pointer(&r.p)), 0)
	if e != 0 {
		return nil, fmt.Errorf("io_uring_setup: %v", e)
	}
	r.fd = int(fd)
	var err error
	sqLen := int(r.p.SqOff.Array + r.p.SqEntries*4)
	if r.sq, err = syscall.Mmap(r.fd, offSQRing, sqLen, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED|syscall.MAP_POPULATE); err != nil {
		return nil, fmt.Errorf("mmap sq: %v", err)
	}
	cqLen := int(r.p.CqOff.Cqes + r.p.CqEntries*cqeSize)
	if r.cq, err = syscall.Mmap(r.fd, offCQRing, cqLen, syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED|syscall.MAP_POPULATE); err != nil {
		return nil, fmt.Errorf("mmap cq: %v", err)
	}
	if r.sqes, err = syscall.Mmap(r.fd, offSQEs, int(r.p.SqEntries*sqeSize), syscall.PROT_READ|syscall.PROT_WRITE, syscall.MAP_SHARED|syscall.MAP_POPULATE); err != nil {
		return nil, fmt.Errorf("mmap sqes: %v", err)
	}
	return r, nil
}

func u32(b []byte, off uint32) *uint32 { return (*uint32)(unsafe.Pointer(&b[off])) }

// fsync submits one IORING_OP_FSYNC for fd and waits for its result.
func (r *ring) fsync(fd int) error {
	tail := atomic.LoadUint32(u32(r.sq, r.p.SqOff.Tail))
	mask := *u32(r.sq, r.p.SqOff.RingMask)
	idx := tail & mask
	sqe := r.sqes[idx*sqeSize : (idx+1)*sqeSize]
	for i := range sqe {
		sqe[i] = 0
	}
	sqe[0] = opFsync
	*(*int32)(unsafe.Pointer(&sqe[4])) = int32(fd)
	*(*uint64)(unsafe.Pointer(&sqe[32])) = uint64(tail) + 1
	*u32(r.sq, r.p.SqOff.Array+idx*4) = idx
	atomic.StoreUint32(u32(r.sq, r.p.SqOff.Tail), tail+1)
	toSubmit := uintptr(1)
	for {
		// A signal (the Go runtime sends them) can end the wait early.
		// Then wait again for the completion, with nothing to submit.
		_, _, e := syscall.Syscall6(sysIoUringEnter, uintptr(r.fd), toSubmit, 1, enterGetEvents, 0, 0)
		if e == syscall.EINTR {
			continue
		}
		if e != 0 {
			return fmt.Errorf("io_uring_enter: %v", e)
		}
		toSubmit = 0
		if atomic.LoadUint32(u32(r.cq, r.p.CqOff.Head)) != atomic.LoadUint32(u32(r.cq, r.p.CqOff.Tail)) {
			break
		}
	}
	head := atomic.LoadUint32(u32(r.cq, r.p.CqOff.Head))
	cmask := *u32(r.cq, r.p.CqOff.RingMask)
	off := r.p.CqOff.Cqes + (head&cmask)*cqeSize
	res := *(*int32)(unsafe.Pointer(&r.cq[off+8]))
	atomic.StoreUint32(u32(r.cq, r.p.CqOff.Head), head+1)
	if res < 0 {
		return fmt.Errorf("IORING_OP_FSYNC: %v", syscall.Errno(-res))
	}
	return nil
}
