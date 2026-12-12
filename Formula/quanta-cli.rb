require "digest"
require "json"

class QuantaCli < Formula
  desc "Develop and edit photographs offline"
  homepage "https://github.com/cyruscook/quanta"

  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.10/quanta-6.12.10-cli-macos-arm64.tar.gz"
    sha256 "53a230e1971da4e2d847ec42f24d25b7b32e65ce9310fdd12dbdc7f7950398ab"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.10/quanta-6.12.10-cli-linux-x86_64.tar.gz"
    sha256 "42aa1104e3457daa8bbdbe9336e2a793c6b002eb7e55702a2a5ac5c65c0288fc"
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
