class Quanta < Formula
  desc "Develop and edit photographs through a CLI and an MCP server"
  homepage "https://github.com/cyruscook/quanta"
  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v6.13.0/quanta-6.13.0-macos-arm64.tar.gz"
    sha256 "a321c9fb6f25ca368f706fbd2d5c2384fef33857b862a4ff9aef43a28c0e6461"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v6.13.0/quanta-6.13.0-linux-x86_64.tar.gz"
    sha256 "676b80622c51c578dc8c6eb1317cd57fb920efe475d853c70ac2cd4778ec1651"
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
