package main

// System call numbers that the syscall package does not export on every arch.
const (
	sysPwritev2 = 287
	sysSyncfs   = 267
)
