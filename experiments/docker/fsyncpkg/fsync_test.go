// Package fsyncpkg has one test that writes 2,000 small blocks with fsync.
// It stands for a test suite that writes files the safe way.
package fsyncpkg

import (
	"os"
	"path/filepath"
	"testing"
)

func TestWriteSync(t *testing.T) {
	f, err := os.Create(filepath.Join(t.TempDir(), "data"))
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	buf := make([]byte, 4096)
	for i := 0; i < 2000; i++ {
		if _, err := f.Write(buf); err != nil {
			t.Fatal(err)
		}
		if err := f.Sync(); err != nil {
			t.Fatal(err)
		}
	}
}
