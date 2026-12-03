// SPDX-License-Identifier: Apache-2.0
package dev.pitcrew.bench;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.Statement;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.TestInstance;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.testcontainers.containers.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

/** One container for each test class, single-statement commits. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
abstract class PostgresBase {
  PostgreSQLContainer<?> db;

  @BeforeAll
  void start() {
    db = new PostgreSQLContainer<>(DockerImageName.parse(System.getenv("BENCH_PG_IMAGE")).asCompatibleSubstituteFor("postgres"));
    Preset p = Preset.load("postgres");
    if (p != null) {
      p.apply(db);
    }
    db.start();
    if (p != null) {
      p.check(db);
    }
  }

  @AfterAll
  void stop() {
    db.stop();
  }

  @ParameterizedTest
  @ValueSource(ints = {0, 1, 2, 3, 4})
  void commits(int table) throws Exception {
    int n = Integer.parseInt(System.getenv().getOrDefault("BENCH_TC_COMMITS", "40"));
    try (Connection c = DriverManager.getConnection(db.getJdbcUrl(), db.getUsername(), db.getPassword());
        Statement s = c.createStatement()) {
      c.setAutoCommit(true);
      s.execute("CREATE TABLE t" + table + " (id serial PRIMARY KEY, v text)");
      for (int i = 0; i < n; i++) {
        s.execute("INSERT INTO t" + table + " (v) VALUES ('row-" + i + "')");
      }
    }
  }
}

class Postgres1Test extends PostgresBase {}

class Postgres2Test extends PostgresBase {}

class Postgres3Test extends PostgresBase {}

class Postgres4Test extends PostgresBase {}
