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
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.8/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "20a87c8b74f4532e9b95b57576182ffda4806a5a536aaecb17fa5ea67601a326"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.8/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.5.8"
      sha256 "8f8665cd00361326363095b13fbee958f966fdf1dd1a2c3a1aca9f82e4b23011"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.8/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "264598111526832233eafa9e789bfdd143a8d4e8870221aa021bb8daf7e20bcc"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.8/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.5.8"
      sha256 "ba423f1558024126a001599eebea074c2e3249a05586c92ec4065ef31ac0eac0"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
