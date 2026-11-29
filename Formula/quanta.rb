class Quanta < Formula
  desc "Develop and edit photographs through a CLI and an MCP server"
  homepage "https://github.com/cyruscook/quanta"
  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v2.1.0/quanta-2.1.0-macos-arm64.tar.gz"
    sha256 "6f8011895546644d01ca6d4fcba8a5fe66385d39c636e74cc5d3ee371f58d981"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v2.1.0/quanta-2.1.0-linux-x86_64.tar.gz"
    sha256 "125df70f4d85ef79a4a5073c5a144e96a98e1dfd40da7f6fdc3dbe1c144db7ac"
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
