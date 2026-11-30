class Quanta < Formula
  desc "Develop and edit photographs through a CLI and an MCP server"
  homepage "https://github.com/cyruscook/quanta"
  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v5.1.0/quanta-5.1.0-macos-arm64.tar.gz"
    sha256 "8aeed03cf03a1a262f7ccc4109c66517d5c2d00143a8ee2628baf042dadb764b"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v5.1.0/quanta-5.1.0-linux-x86_64.tar.gz"
    sha256 "7ccd71f4c28618ae25632c7b397722a5b8f3c3fd5bba7797c38a3b137977ed38"
  end

  on_macos do
    depends_on arch: :arm64
  end

  on_linux do
    depends_on arch: :x86_64
  end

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
