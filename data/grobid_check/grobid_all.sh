#!/bin/bash
# Send every PDF in data/raw to GROBID, keeping page coordinates, into data/tei_coords/
for pdf in data/raw/*.pdf; do
  id=$(basename "$pdf" .pdf)
  [ -s "data/tei_coords/$id.tei.xml" ] && continue
  curl -s -o "data/tei_coords/$id.tei.xml" \
    -F input=@"$pdf" \
    -F teiCoordinates=p -F teiCoordinates=head -F teiCoordinates=figure \
    http://localhost:8070/api/processFulltextDocument
  echo "$id done"
done
