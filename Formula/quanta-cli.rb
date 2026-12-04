require "digest"
require "json"

class QuantaCli < Formula
  desc "Develop and edit photographs offline"
  homepage "https://github.com/cyruscook/quanta"

  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.8/quanta-6.12.8-cli-macos-arm64.tar.gz"
    sha256 "bb3ead6de4a40ab1d793c5f9bc9df120da2df2116e58706a50ec1ac92d2e8bcb"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.8/quanta-6.12.8-cli-linux-x86_64.tar.gz"
    sha256 "eb4368b0f8baa986d361d1ccb989e355dce5debc0b821b9d50121f26092bcf31"
  end

  on_macos do
    depends_on arch: :arm64
  end

  on_linux do
    depends_on arch: :x86_64
  end

  conflicts_with "quanta", because: "both provide the quanta executable"

  def install
    bin.install "quanta"
    pkgshare.install "BINARY-NOTICE.md", "BUILDINFO", "DEPENDENCY-LICENSES.tsv", "RAWLER-LGPL-2.1.txt", "licenses"
    pkgshare.install "runtime", "offline-packs", "skills"
    pkgshare.install "quanta-#{version}-source.tar.gz", "quanta-#{version}-source.tar.gz.sha256"
  end

  test do
    assert_match "quanta #{version}", shell_output("#{bin}/quanta --version")
    source = "quanta-#{version}-source"
    fixture = "#{source}/tests/fixtures/orientation/portrait-6.jpg"
    system "tar", "-xzf", pkgshare/"#{source}.tar.gz", fixture
    document = (testpath/"photo.quanta").to_s
    run = lambda do |command, **request|
      payload = JSON.generate({ document: document }.merge(request))
      JSON.parse(pipe_output("#{bin}/quanta #{command} --json -", payload, 0))
    end

    base = run.call("open", source: (testpath/fixture).to_s).fetch("head")
    candidate = run.call("apply", base_revision: base, edits: [
      {
        action: "insert",
        node:   { id: "lift", type: "exposure", version: 1, params: { ev: 0.35 } },
      },
    ]).fetch("revision").fetch("id")
    result = run.call("compare", revision: base, other_revision: candidate, mode: "aligned", long_edge: 160)
    assert_equal candidate, result.fetch("other_revision")
    run.call("save", revision: candidate, expected_head: base)
    output = testpath/"output.png"
    receipt = run.call("export", revision: candidate, destination: output.to_s, format: "png")
    assert_equal Digest::SHA256.file(output).hexdigest, receipt.fetch("digest")
    snapshot = testpath/"backup.quanta"
    run.call("backup", destination: snapshot.to_s)
    assert_equal candidate, run.call("open", document: snapshot.to_s).fetch("head")
  end
end
