class Quanta < Formula
  desc "Develop and edit photographs through a CLI and an MCP server"
  homepage "https://github.com/cyruscook/quanta"
  version "6.12.8"
  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.8/quanta-6.12.8-macos-arm64.tar.gz"
    sha256 "ded937dabc5ca5f18c77bb07312cdf82ae32aefeb20245b3be23404cc9497eec"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.8/quanta-6.12.8-linux-x86_64.tar.gz"
    sha256 "bf7b5b8c8ff71189b06af2cb14617db54e317dfa928f663036639facdf524805"
  end

  on_macos do
    depends_on arch: :arm64
  end

  on_linux do
    depends_on arch: :x86_64
  end

  conflicts_with "quanta-cli", because: "both provide the quanta executable"

  def install
    bin.install "quanta", "quanta-mcp"
    pkgshare.install "BINARY-NOTICE.md", "BUILDINFO", "DEPENDENCY-LICENSES.tsv", "RAWLER-LGPL-2.1.txt", "licenses"
    pkgshare.install "quanta-#{version}-source.tar.gz", "quanta-#{version}-source.tar.gz.sha256"
  end

  test do
    assert_match version.to_s, shell_output("#{bin}/quanta --version")
    request = <<~JSON
      {"jsonrpc":"2.0","id":1,"method":"initialize","params":{
        "protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"homebrew","version":"1"}
      }}
    JSON
    assert_match '"name":"quanta-mcp"', pipe_output(bin/"quanta-mcp", request.delete("\n") + "\n", 0)
    assert_path_exists pkgshare/"quanta-#{version}-source.tar.gz"
  end
end
