FROM chrislusf/seaweedfs:latest

COPY s3.json /etc/seaweedfs/s3.json

EXPOSE 9000 8333 9333 8888

CMD ["server", "-dir=/data", "-s3", "-s3.port=9000", "-s3.config=/etc/seaweedfs/s3.json"]
