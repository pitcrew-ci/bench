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
import org.testcontainers.containers.MySQLContainer;
import org.testcontainers.utility.DockerImageName;

/** One container for each test class, single-statement commits. */
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
abstract class MySqlBase {
  MySQLContainer<?> db;

  @BeforeAll
  void start() {
    db = new MySQLContainer<>(DockerImageName.parse(System.getenv("BENCH_MYSQL_IMAGE")).asCompatibleSubstituteFor("mysql"));
    Preset p = Preset.load("mysql");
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
      s.execute("CREATE TABLE t" + table + " (id INT AUTO_INCREMENT PRIMARY KEY, v VARCHAR(40))");
      for (int i = 0; i < n; i++) {
        s.execute("INSERT INTO t" + table + " (v) VALUES ('row-" + i + "')");
      }
    }
  }
}

class MySql1Test extends MySqlBase {}

class MySql2Test extends MySqlBase {}

class MySql3Test extends MySqlBase {}

class MySql4Test extends MySqlBase {}
