// SPDX-License-Identifier: Apache-2.0
package dev.pitcrew.bench;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.testcontainers.containers.GenericContainer;

/**
 * Reads the preset file (BENCH_PRESET_JSON) and applies it to a container.
 * The file is written by the bench harness. It has the shape
 * {"name": {"command": [...], "env": {...}, "tmpfs": [...]}}. A small reader
 * keeps the project free of a JSON dependency.
 */
final class Preset {
  List<String> command = new ArrayList<>();
  Map<String, String> env = new LinkedHashMap<>();
  List<String> tmpfs = new ArrayList<>();

  static Preset load(String name) {
    String file = System.getenv("BENCH_PRESET_JSON");
    if (file == null || file.isEmpty()) {
      return null;
    }
    try {
      String text = Files.readString(Path.of(file));
      int at = text.indexOf("\"" + name + "\"");
      if (at < 0) {
        return null;
      }
      String body = text.substring(at);
      Preset p = new Preset();
      p.command = strings(section(body, "command", '[', ']'));
      p.tmpfs = strings(section(body, "tmpfs", '[', ']'));
      Matcher m = Pattern.compile("\"([^\"]+)\"\\s*:\\s*\"([^\"]*)\"").matcher(section(body, "env", '{', '}'));
      while (m.find()) {
        p.env.put(m.group(1), m.group(2));
      }
      return p;
    } catch (IOException e) {
      throw new IllegalStateException(e);
    }
  }

  private static String section(String body, String key, char open, char close) {
    int k = body.indexOf("\"" + key + "\"");
    int a = body.indexOf(open, k);
    int b = body.indexOf(close, a);
    return body.substring(a + 1, b);
  }

  private static List<String> strings(String text) {
    List<String> out = new ArrayList<>();
    Matcher m = Pattern.compile("\"((?:[^\"\\\\]|\\\\.)*)\"").matcher(text);
    while (m.find()) {
      out.add(m.group(1).replace("\\\"", "\""));
    }
    return out;
  }

  void apply(GenericContainer<?> container) {
    if (!command.isEmpty()) {
      container.withCommand(command.toArray(new String[0]));
    }
    env.forEach(container::withEnv);
    for (String folder : tmpfs) {
      container.withTmpFs(Map.of(folder, "rw,size=1g"));
    }
  }

  /** Fails when the preset command is not in the started container (docker inspect). */
  void check(GenericContainer<?> container) {
    if (command.isEmpty()) {
      return;
    }
    String[] cmd = container.getContainerInfo().getConfig().getCmd();
    if (cmd == null || !List.of(cmd).contains(command.get(0))) {
      throw new AssertionError("the preset command is not in the container");
    }
  }
}
