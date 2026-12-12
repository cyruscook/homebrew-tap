class Quanta < Formula
  desc "Develop and edit photographs through a CLI and an MCP server"
  homepage "https://github.com/cyruscook/quanta"
  if OS.mac?
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.10/quanta-6.12.10-macos-arm64.tar.gz"
    sha256 "90bcfcd5d9665b88bb254542c7760dbd569f43af6659b4823c41e04ce626c2be"
  else
    url "https://github.com/cyruscook/quanta/releases/download/v6.12.10/quanta-6.12.10-linux-x86_64.tar.gz"
    sha256 "be6b49855d2b5d868b16ab6d0cd0f516652bc430986dc87bd806318510708ff4"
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
