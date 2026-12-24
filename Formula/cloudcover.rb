class Cloudcover < Formula
  desc "Analyze cloud SDK usage and generate permission policies"
  homepage "https://github.com/cyruscook/cloudcover"
  license "MIT"
  version_scheme 1

  livecheck do
    url :homepage
    regex(/^cloudcover-cli-v(\d+(?:\.\d+)+)$/i)
    strategy :git
  end

  on_macos do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.6/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "769994061a2aa58dafdeb23de3e65ec1422de0e5180f75a536b0ec1043ad75f2"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.6/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.5.6"
      sha256 "e5fa959723124541c3fa97840efe7faa83b8abdd35f5294715dda6980c569319"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.6/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "8a7558de831af0577176164af25a7887df0a6286e7fecd84a401c7691524ea39"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.6/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.5.6"
      sha256 "0955ff13f4f92fb531392d700f34e4253215b182b03bbe1bb1c3349c7a9a5486"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
