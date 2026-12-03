class Quanta < Formula
  desc "Develop and edit photographs through a CLI and an MCP server"
  homepage "https://github.com/cyruscook/quanta"
  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.0/quanta-6.12.0-macos-arm64.tar.gz"
    sha256 "77d39e53522dde15934ad07f6f9a5d0c829347c1c705f84ac26ead3791d99208"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.0/quanta-6.12.0-linux-x86_64.tar.gz"
    sha256 "0c41e5317903d5919d2d513e4ddc01c5ec7bb39d3fa598c376576d8b33fc368a"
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
