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
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.5/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "e2f9ec6e46c9bdd76e84fdb5a4ecd4ec121b8a0ea01b1c87b8b7f5858f265293"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.5/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.5.5"
      sha256 "57639d7afecd7511c4bd38e328dbf184862914625f23b77831c7e9b4a4e0da48"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.5/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "1cb09d3338bc53dce40feaf7acd8ba44cace49cd5c844351b4b3326e656a9c29"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.5/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.5.5"
      sha256 "3b8adb6b62048ccef6a89c0d4729205dc5c3e04233535afb81d52e13e95d54e4"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
