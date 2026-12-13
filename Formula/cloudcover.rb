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
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.4/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "3107995461b6a230848c0fd3ac0b11f6f2f83ca50c59b054ef6a2a0ddcc49caa"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.4/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.5.4"
      sha256 "a4f7650bec5435b5505a6c529d29b32b0db5714a938c885d57f5cf6211da9a78"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.4/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "c639489adb8c877c14b8bb1649927abd37ef6b860d9fbc862c6d59655c74220a"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.4/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.5.4"
      sha256 "3ba262843cb5b08afdefbb93f0389c4f778b52b694040792de8a531e9ab99eb5"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
