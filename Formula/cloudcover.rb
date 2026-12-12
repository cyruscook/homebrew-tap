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
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.3/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "87b03bd9c9eb716c33e0377f8f54ac6c06d612eff970676cef916d245c9762dd"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.3/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.5.3"
      sha256 "2032d9c1ff199f4af3c58f1db9ab473efaf66361f6f3e78afc30d0a0fe50ce8c"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.3/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "7c47e687b1678c0db8f620d1141c7b0906790c0f194ff702f954b8d9382bea6a"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.3/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.5.3"
      sha256 "a23459f5fa64e320f0d1eda603c5d7a4faf62a264fbdaf01887ed4089b572c23"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
