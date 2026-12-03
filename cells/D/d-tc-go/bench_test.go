// SPDX-License-Identifier: Apache-2.0

// Package tcgo is the test project of d-tc-go: one container for each test
// group and single-statement commits. When BENCH_PRESET_JSON names a file,
// the project applies the preset values with the Testcontainers API.
package tcgo

import (
	"context"
	"database/sql"
	"encoding/json"
	"fmt"
	"os"
	"strconv"
	"testing"

	_ "github.com/go-sql-driver/mysql"
	_ "github.com/jackc/pgx/v5/stdlib"
	"github.com/testcontainers/testcontainers-go"
	"github.com/testcontainers/testcontainers-go/modules/mysql"
	"github.com/testcontainers/testcontainers-go/modules/postgres"
)

type preset struct {
	Command []string          `json:"command"`
	Env     map[string]string `json:"env"`
	Tmpfs   []string          `json:"tmpfs"`
}

func loadPreset(name string) *preset {
	path := os.Getenv("BENCH_PRESET_JSON")
	if path == "" {
		return nil
	}
	data, err := os.ReadFile(path)
	if err != nil {
		return nil
	}
	all := map[string]preset{}
	if err := json.Unmarshal(data, &all); err != nil {
		return nil
	}
	p, ok := all[name]
	if !ok {
		return nil
	}
	return &p
}

// options turns a preset into Testcontainers customizers.
func options(p *preset) []testcontainers.ContainerCustomizer {
	if p == nil {
		return nil
	}
	var out []testcontainers.ContainerCustomizer
	if len(p.Command) > 0 {
		out = append(out, testcontainers.WithCmd(p.Command...))
	}
	if len(p.Env) > 0 {
		out = append(out, testcontainers.WithEnv(p.Env))
	}
	if len(p.Tmpfs) > 0 {
		tmpfs := map[string]string{}
		for _, folder := range p.Tmpfs {
			tmpfs[folder] = "rw,size=1g"
		}
		out = append(out, testcontainers.WithTmpfs(tmpfs))
	}
	return out
}

// checkPreset fails the test when the preset command is not in the container.
func checkPreset(t *testing.T, ctx context.Context, c testcontainers.Container, p *preset) {
	t.Helper()
	if p == nil || len(p.Command) == 0 {
		return
	}
	info, err := c.Inspect(ctx)
	if err != nil {
		t.Fatal(err)
	}
	for _, arg := range info.Config.Cmd {
		if arg == p.Command[0] {
			return
		}
	}
	t.Fatalf("the preset command is not in the container: %v", info.Config.Cmd)
}

func commits() int {
	n, err := strconv.Atoi(os.Getenv("BENCH_TC_COMMITS"))
	if err != nil || n <= 0 {
		return 40
	}
	return n
}

func exerciseDB(t *testing.T, db *sql.DB, query string, create string) {
	t.Helper()
	if _, err := db.Exec(create); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < commits(); i++ {
		if _, err := db.Exec(query, fmt.Sprintf("row-%d", i)); err != nil {
			t.Fatal(err)
		}
	}
}

func TestPostgres(t *testing.T) {
	ctx := context.Background()
	image := os.Getenv("BENCH_PG_IMAGE")
	p := loadPreset("postgres")
	for group := 0; group < 4; group++ {
		t.Run(fmt.Sprintf("group%d", group), func(t *testing.T) {
			opts := append([]testcontainers.ContainerCustomizer{
				postgres.WithDatabase("bench"), postgres.WithUsername("postgres"), postgres.WithPassword("postgres"),
				postgres.BasicWaitStrategies(),
			}, options(p)...)
			c, err := postgres.Run(ctx, image, opts...)
			if err != nil {
				t.Fatal(err)
			}
			defer func() { _ = testcontainers.TerminateContainer(c) }()
			checkPreset(t, ctx, c, p)
			dsn, err := c.ConnectionString(ctx, "sslmode=disable")
			if err != nil {
				t.Fatal(err)
			}
			db, err := sql.Open("pgx", dsn)
			if err != nil {
				t.Fatal(err)
			}
			defer db.Close()
			for tc := 0; tc < 5; tc++ {
				exerciseDB(t, db, fmt.Sprintf("INSERT INTO t%d (v) VALUES ($1)", tc),
					fmt.Sprintf("CREATE TABLE t%d (id serial PRIMARY KEY, v text)", tc))
			}
		})
	}
}

func TestMySQL(t *testing.T) {
	ctx := context.Background()
	image := os.Getenv("BENCH_MYSQL_IMAGE")
	p := loadPreset("mysql")
	for group := 0; group < 4; group++ {
		t.Run(fmt.Sprintf("group%d", group), func(t *testing.T) {
			opts := append([]testcontainers.ContainerCustomizer{
				mysql.WithDatabase("bench"), mysql.WithUsername("root"), mysql.WithPassword("pw"),
			}, options(p)...)
			c, err := mysql.Run(ctx, image, opts...)
			if err != nil {
				t.Fatal(err)
			}
			defer func() { _ = testcontainers.TerminateContainer(c) }()
			checkPreset(t, ctx, c, p)
			dsn, err := c.ConnectionString(ctx)
			if err != nil {
				t.Fatal(err)
			}
			db, err := sql.Open("mysql", dsn)
			if err != nil {
				t.Fatal(err)
			}
			defer db.Close()
			for tc := 0; tc < 5; tc++ {
				exerciseDB(t, db, fmt.Sprintf("INSERT INTO t%d (v) VALUES (?)", tc),
					fmt.Sprintf("CREATE TABLE t%d (id INT AUTO_INCREMENT PRIMARY KEY, v VARCHAR(40)) ENGINE=InnoDB", tc))
			}
		})
	}
}
