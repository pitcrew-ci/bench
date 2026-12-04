// Command probe prints what fsync and fdatasync return on a file descriptor that is not open.
// The kernel gives EBADF. A nosync filter gives 0.
//
// Usage:
//
//	probe            print the result for this process
//	probe grandchild start a child that starts a grandchild; each prints its result
package main

import (
	"fmt"
	"os"
	"os/exec"
	"syscall"
)

func report(who string) {
	fmt.Printf("probe %s fsync_badfd=%v fdatasync_badfd=%v\n", who, syscall.Fsync(-1), syscall.Fdatasync(-1))
}

func main() {
	if len(os.Args) > 1 && os.Args[1] == "grandchild" {
		report("child")
		c := exec.Command(os.Args[0])
		c.Stdout, c.Stderr = os.Stdout, os.Stderr
		if err := c.Run(); err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
		return
	}
	report("process")
}
