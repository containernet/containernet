ARG OS_VERSION="22.04"
FROM ubuntu:${OS_VERSION}
ENV DEBIAN_FRONTEND=noninteractive
ARG PYTHON_VERSION=3.11
ARG RAY_VERSION=2.8.0

# Update, add repositories, and install dependencies
RUN apt update && \
    apt install -y --no-install-recommends \
        wget \
        ca-certificates \
        python${PYTHON_VERSION} && \
    ln -s /usr/bin/python${PYTHON_VERSION} /usr/bin/python

# Install pip
RUN wget https://bootstrap.pypa.io/get-pip.py && \
    python get-pip.py && \
    rm get-pip.py

# Install required Python packages
# Newer torch versions need a newer Python 3.11 than the one of Ubuntu 22.04.
# Ray 2.8 needs pkg_resources, which setuptools 82 removed.
# The Ray 2.8 dashboard needs async-timeout, which aiohttp does not install
# on Python 3.11, and a protobuf older than 5.
RUN pip install torch==2.1.2 torchvision==0.16.2 "numpy<2" "setuptools<81" "ray[default]"==${RAY_VERSION} async-timeout "protobuf<5" tqdm

# Install additional tools for containernet
RUN apt install -y --no-install-recommends \
        vim \
		net-tools \
		iputils-ping \
        iproute2

COPY code ./code
WORKDIR /code
