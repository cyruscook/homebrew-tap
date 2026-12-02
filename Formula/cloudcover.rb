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
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.4.1/cloudcover-cli-aarch64-apple-darwin.tar.gz"
      sha256 "166edf085f7b8824570a8a6f1e9844dc209d63c04223a219eb461ebe28f221d4"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.4.1/cloudcover-cli-x86_64-apple-darwin.tar.gz"
      version "0.4.1"
      sha256 "b1ba9ea2ec099a1f8c695b336e6407441f699952424453da1c9e1df822735ea5"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.4.1/cloudcover-cli-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "4d7c161254866858092d56e680c6881f80ef5b37a264c63e387a4a229e5270dd"
    end
    on_intel do
      url "https://github.com/cyruscook/cloudcover/releases/download/cloudcover-cli-v0.4.1/cloudcover-cli-x86_64-unknown-linux-gnu.tar.gz"
      version "0.4.1"
      sha256 "92c2a4fe5e06dbd97c0b31c11e58c7c6742e34f6ec479f9b094e74928cfd69ea"
    end
  end

  def install
    bin.install "cloudcover"
  end

  test do
    assert_match "Usage: cloudcover policy", shell_output("#{bin}/cloudcover --help")
  end
end
