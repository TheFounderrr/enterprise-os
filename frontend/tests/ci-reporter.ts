import { writeFileSync } from "node:fs";
import type { Reporter, TestCase, TestResult } from "@playwright/test/reporter";

export default class CiReporter implements Reporter {
  private results: string[] = [];

  onTestEnd(test: TestCase, result: TestResult) {
    this.results.push(`${test.parent.project()?.name ?? "browser"} ${test.location.line} ${result.status} ${result.duration}ms`);
  }

  onEnd() {
    writeFileSync("ci-browser-results.txt", "Project Test-line Status Duration\n" + this.results.join("\n") + "\n");
  }
}
