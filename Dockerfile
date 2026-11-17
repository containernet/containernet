FROM ubuntu:24.04
LABEL maintainer="manuel@peuster.de"
ENV TZ=Europe/PARIS \
    DEBIAN_FRONTEND=noninteractive

# The playbook installs the other packages
RUN apt-get update \
    && apt-get install -y ansible sudo

# install containernet (using its Ansible playbook)
COPY . /containernet
WORKDIR /containernet/ansible
RUN ansible-playbook -i "localhost," -c local --skip-tags "notindocker" install.yml
WORKDIR /containernet
ENV VIRTUAL_ENV=/opt/venv
RUN python3 -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
# The playbook installed mnexec. The man page of mn needs the packages of pip.
RUN pip install ".[test]" && make install-manpages

# tell containernet that it runs in a container
ENV CONTAINERNET_NESTED=1

# Important: This entrypoint is required to start the OVS service
ENTRYPOINT ["util/docker/entrypoint.sh"]
CMD ["python3", "examples/containernet_example.py"]
