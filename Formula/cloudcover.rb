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
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.1/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "572535f884ee9f5efc56f530248307c23b8404312949dfe9dbd27be73871b457"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.1/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.5.1"
      sha256 "912f59b59ddd28cb6f38ff9ff60b9d93344761e0b27218ab7112f5b89f1bded6"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.1/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "035f132d672aa3f8d9bb0b611ee0f6fceed527a5b22086adbcc6f7e007ac23e9"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.1/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.5.1"
      sha256 "fda932e8e972b8ace16bbbb241c7b75bdc2018ad354d265422b19e4e59ff684d"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
