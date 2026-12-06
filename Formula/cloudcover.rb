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
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.2/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "07509756a3b5c0e8ebb2619ca62960d56a0e2b3d9c9be07b71a842e5a53d7580"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.2/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.5.2"
      sha256 "21cc41de7f6282df6b946e8a63fc2683103eb65cb4f42b9539ac5b8bb368e538"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.2/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "0788a615515e86e9e2d587ca8388240884b91b6ed8304a104a932f4407322050"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.5.2/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.5.2"
      sha256 "db4a80672756a54f8908251f848987e3934d463e4e269a5567a1fdcec04b8c67"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
